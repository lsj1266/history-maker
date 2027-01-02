# -*- coding: utf-8 -*-
"""v2.3.93 — 🚫 머니체크 TV 폐가·허브·어두운 사진 차단 + 쇼핑카트 썸네일 감점 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2393 -v

2027-01-02 성재님이 선택 카드에서 **「1️⃣ 폐가·어두운 사진 차단 필터 추가해서 깔끔하게 재제작 (0원 · 추천)」**
을 승인하셨다. v2.3.92 외래진료 300회 편(`auto270102-190816-709`)은 Gemini Charon 51문단 · 심화 품질
100/100 · 실사 72%(고유 58장 · 중복 0) · 글자 카드 0% 로 구조는 좋았지만, 눈 검수에서 두 가지가 남았다:
  ① 자체 검수 차단 — `03/81 힐링허브/아로마 오일 세트`(herbal·flower-essence·homeopathy 태그)
  ② 콘택트시트 — 무료 스톡에서 온 **폐병원 병동·폐 복도·어두운 폐가 사진 4장**(2·6·9·11번 칸)
  그리고 썸네일이 `medical bill receipt` 검색이 끌어온 **유로화 동전 쇼핑카트** 사진이었다.

이 시험은 그 수리(차단 단어 확장 · 밝기 하한선 105 / 어두운 픽셀 비율 45% · 쇼핑카트 감점 ·
밝고 깔끔한 검색어 · 사물 검색어 허용)를 검증한다.
"""
import io
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import health as health_mod          # noqa: E402
from engine import photo_pool as pool_mod        # noqa: E402

TOPIC = ("2027년 1월 1일부터 외래진료 연 300회 초과 시 301번째 진료부터 본인부담 90%(종전 365회): "
         "의원 3만 원 진료 9,000→27,000원, 18세 미만 아동·임산부·산정특례·중증장애인 제외, "
         "약국·투약일수·건강검진은 횟수 미포함, 90% 부담분은 본인부담상한제 환급 제외")
TITLE = "2027년 병원비 3배 폭탄? 연 300회 넘으면 90% 냅니다"


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, color, size=(1280, 720)):
    """단색 JPEG — 평균 휘도를 정확히 정할 수 있다."""
    from PIL import Image
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.new("RGB", size, color).save(path, "JPEG", quality=95)
    return path


def _jpeg(path, size=(1280, 720), base=(170, 160, 150), seed=0):
    """v2.3.92 시험과 같은 밝은 무작위 사진(평균 ~150)."""
    import random
    from PIL import Image, ImageDraw
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    rnd = random.Random(int(seed) * 7919 + 13)
    im = Image.new("RGB", size, base)
    d = ImageDraw.Draw(im)
    for _ in range(14):
        x0, y0 = rnd.randrange(size[0]), rnd.randrange(size[1])
        d.rectangle([x0, y0, x0 + rnd.randrange(40, 220), y0 + rnd.randrange(30, 160)],
                    fill=(rnd.randrange(60, 250), rnd.randrange(60, 250), rnd.randrange(60, 250)))
    im.save(path, "JPEG", quality=90)
    return path


def _cand(sid, query, title=None, tags=None, source="pixabay"):
    return {"id": str(sid), "url": "https://img.example/%s.jpg" % sid,
            "title": title or ("%s photo %s" % (query, sid)), "tags": (query if tags is None else tags),
            "description": "", "creator": "tester", "license": "CC BY 4.0",
            "source": source, "page": "https://example/x", "width": 1600, "height": 900}


# ------------------------------------------------------------------ ① 폐가·공포·어둠 차단
class AbandonedBlockTest(unittest.TestCase):
    def _rec(self, title, tags=""):
        return {"title": title, "tags": tags, "description": ""}

    def test_abandoned_horror_words_are_blocked(self):
        for t in ("abandoned hospital ward with beds",
                  "derelict factory interior",
                  "urbex urban exploration hallway",
                  "haunted asylum corridor",
                  "horror house at night",
                  "creepy dark hallway",
                  "spooky abandoned room",
                  "ghost in corridor",
                  "ancient ruin stone wall",
                  "ruins of building",
                  "decay peeling wall paint",
                  "decayed wooden door",
                  "rust metal door",
                  "rusted old window",
                  "broken window glass",
                  "collapsed roof",
                  "deserted street at night",
                  "dilapidated house",
                  "eerie hallway",
                  "dark corridor with shadow",
                  "moody dark interior",
                  "empty old hospital room",
                  "apocalypse city",
                  "post apocalyptic ruins",
                  "old hospital facade",
                  "psychiatric ward",
                  "narrow alley at night",
                  "slum street",
                  "wooden shack",
                  "ruined building",
                  "damaged wall plaster"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)

    def test_tags_alone_block_abandoned_photos(self):
        # 2027-01-02 콘택트시트 2번 칸(폐병원 병동)의 실제 Pixabay 태그
        rec = self._rec("hospital ward",
                        "abandoned, hospital, ward, sickroom, sanatorium, gurney, bed, stretcher, "
                        "blood, grunge, dirty, old, broken")
        self.assertTrue(pool_mod._bad_scene(rec))
        # 11번 칸(어두운 폐가 방)
        rec2 = self._rec("old room",
                         "abandoned, corridor, hallway, interior, door, window, tile, wall, shadow, "
                         "dark, moody, decay")
        self.assertTrue(pool_mod._bad_scene(rec2))

    def test_bright_clean_medical_photos_stay_allowed(self):
        good = [
            ("bright hospital corridor", "hospital, corridor, hallway, clinic, healthcare, medical, interior, empty, clean, door, floor"),
            ("clinic waiting room", "waiting-room, reception, clinic, office, interior, chair, armchair, modern, minimal, clean"),
            ("medical bill receipt", "money, bill, receipt, calculator, budget, finance, accounting, expense, cost"),
            ("prescription paper", "prescription, paper, document, medicine, desk, pen"),
            ("stethoscope on white desk", "stethoscope, medical, healthcare, clinic, hospital, medicine, desk, equipment"),
            ("hospital building exterior", "hospital, clinic, university, medical, building, architecture, facade, modern, campus"),
            ("spacious waiting room", "waiting room spacious clean modern interior"),
        ]
        for t, tg in good:
            self.assertFalse(pool_mod._bad_scene(self._rec(t, tg)), t)
        # 단어 중간 매칭 오탐 없음: "spa" 가 "spacious" 에 걸리면 안 된다
        self.assertFalse(pool_mod._word_hit("spacious waiting room", {"spacious", "waiting", "room"},
                                            pool_mod._BAD_HERB_WORDS))

    def test_offtopic_animal_figurine_hotel_lab_blocked(self):
        self.assertTrue(pool_mod._bad_scene(self._rec(
            "cat in clinic", "cat, ginger, tabby, feline, pet, veterinarian, veterinary-clinic, examination-table")))
        self.assertTrue(pool_mod._bad_scene(self._rec("doctor figurine", "figurine, doctor, miniature, toy, statuette")))
        self.assertTrue(pool_mod._bad_scene(self._rec("hotel resort building", "hotel, resort, apartment, building, modern")))
        self.assertTrue(pool_mod._bad_scene(self._rec("laboratory", "laboratory, scientist, chemist, research, microscope")))


# ------------------------------------------------------------------ ② 허브·아로마·스파 차단 (03/81)
class HerbBlockTest(unittest.TestCase):
    def _rec(self, title, tags=""):
        return {"title": title, "tags": tags, "description": ""}

    def test_herb_aroma_spa_words_are_blocked(self):
        for t in ("essential oil bottles on table",
                  "aroma diffuser",
                  "aromatherapy oil set",
                  "healing herb bundle",
                  "herbal tea cup",
                  "spa stones and towel",
                  "massage oil bottle",
                  "mortar and pestle herbs",
                  "incense sticks",
                  "lavender flowers",
                  "eucalyptus leaves",
                  "dried flower bouquet",
                  "potpourri bowl",
                  "wellness oil set",
                  "tea tree leaf"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)

    def test_actual_v2392_blocked_aroma_set_tags_are_blocked(self):
        # 자체 검수 차단 03/81 '힐링허브/아로마 오일 세트' — medicine box 검색에서 온 실제 태그
        rec = self._rec("flower-essence remedy dropper bottle set box packaging",
                        "flower-essence, remedy, dropper, bottle, set, box, packaging, alternative-medicine, "
                        "natural, wellness, therapy, homeopathy, herbal, floral, clematis, purple, product, "
                        "collection, white-background, essence")
        self.assertTrue(pool_mod._bad_scene(rec))
        rec2 = self._rec("traditional chinese medicine cabinet",
                         "traditional-chinese-medicine, herbal-medicine, apothecary, dispensary, herb, "
                         "weighing-scale, drawer, cabinet, clinic, wellness, healing")
        self.assertTrue(pool_mod._bad_scene(rec2))
        rec3 = self._rec("essential oil", "essential-oil, aromatherapy, spa, bottle, glass-bottle, wellness, "
                                          "relaxation, massage, herbal")
        self.assertTrue(pool_mod._bad_scene(rec3))

    def test_medicine_photos_still_allowed(self):
        for t, tg in (("medicine box on table", "medicine, box, tablet, pharmacy, healthcare"),
                      ("pills blister pack", "medicine, medication, tablet, pill, capsule, pharmaceutical"),
                      ("pill organizer", "pill-organizer, pill-dispenser, medicine, tablet, capsule, weekly")):
            self.assertFalse(pool_mod._bad_scene(self._rec(t, tg)), t)


# ------------------------------------------------------------------ ③ 밝기 하한선 (평균 105 · 어두운 픽셀 45%)
class BrightnessGateTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2393br_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_constants_match_brief(self):
        self.assertEqual(pool_mod.MONEY_MIN_LUMA, 105.0)
        self.assertEqual(pool_mod.MONEY_MAX_DARK_RATIO, 0.45)
        self.assertEqual(pool_mod.MONEY_DARK_PIXEL, 45)
        self.assertEqual(pool_mod.SHOPPING_PENALTY, 5.0)

    def test_tone_stats_measures_mean_and_dark_ratio(self):
        dark = _solid(os.path.join(self.td, "dark.jpg"), (40, 40, 40))
        bright = _solid(os.path.join(self.td, "bright.jpg"), (220, 220, 220))
        mid = _solid(os.path.join(self.td, "mid.jpg"), (85, 85, 85))
        dm, dd = pool_mod.tone_stats(dark)
        bm, bd = pool_mod.tone_stats(bright)
        mm, md = pool_mod.tone_stats(mid)
        self.assertLess(dm, 60)
        self.assertGreater(dd, 0.9)
        self.assertGreater(bm, 200)
        self.assertLess(bd, 0.05)
        self.assertLess(mm, 105)          # 85 는 예전 하한(58)은 넘지만 새 하한(105)에는 못 미친다

    def test_collect_pool_rejects_dark_mid_and_dark_ratio_heavy(self):
        """평균 105 미만 · 어두운 픽셀 45% 초과는 즉시 제외, 밝은 사진만 남는다."""
        from PIL import Image, ImageDraw
        # 반반(검정 50% + 흰색 50%) — 평균은 ~127 로 105 를 넘지만 어두운 픽셀 비율이 50% > 45%
        half = os.path.join(self.td, "half.jpg")
        im = Image.new("RGB", (1280, 720), (255, 255, 255))
        ImageDraw.Draw(im).rectangle([0, 0, 1279, 359], fill=(0, 0, 0))
        im.save(half, "JPEG", quality=95)

        def make(kind):
            if kind == "bright":
                return lambda p: _jpeg(p, seed=3)
            if kind == "dark":
                return lambda p: _solid(p, (40, 40, 40))
            if kind == "mid":
                return lambda p: _solid(p, (85, 85, 85))
            return lambda p: shutil.copyfile(half, p)

        for kind in ("bright",):
            pass
        cands = [_cand("bright1", "hospital corridor"), _cand("dark1", "hospital corridor"),
                 _cand("mid1", "hospital corridor"), _cand("half1", "hospital corridor")]

        def searcher(q, s, limit=10, page=1):
            return [dict(c) for c in cands]

        def dl(u, dest):
            sid = re.search(r"/(\w+)\.jpg", u).group(1)
            return make(sid.rstrip("0123456789"))(dest)

        res = pool_mod.collect_pool(["bright hospital corridor"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5, per_keyword=5,
                                    max_photos=5, min_luma=pool_mod.MONEY_MIN_LUMA,
                                    max_dark_ratio=pool_mod.MONEY_MAX_DARK_RATIO)
        ids = [p["id"] for p in res["photos"]]
        self.assertEqual(ids, ["bright1"])
        self.assertEqual(res["stats"]["rejected"]["dark"], 3)
        rec = res["photos"][0]
        self.assertGreaterEqual(rec["brightness"], 105.0)
        self.assertLessEqual(rec["darkRatio"], 0.45)

    def test_collect_pool_default_keeps_old_behaviour_without_dark_ratio(self):
        """max_dark_ratio 를 안 주면(다른 모드) 예전처럼 min_luma 58 만 본다."""
        def searcher(q, s, limit=10, page=1):
            return [_cand("mid1", q)]

        def dl(u, dest):
            return _solid(dest, (85, 85, 85))

        res = pool_mod.collect_pool(["hospital corridor"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5, per_keyword=5,
                                    max_photos=5)
        self.assertEqual([p["id"] for p in res["photos"]], ["mid1"])

    def test_money_build_pool_applies_brightness_gate(self):
        """_money_build_pool 은 항상 MONEY_MIN_LUMA(105) · MONEY_MAX_DARK_RATIO(45%) 로 거른다."""
        seq = {"n": 0}

        def searcher(q, s, limit=10, page=1):
            seq["n"] += 1
            return [_cand("d%d_%d_%d" % (seq["n"], page, k), q) for k in range(3)]

        def dl(u, dest):
            sid = re.search(r"/(d[\d_]+)\.jpg", u).group(1)
            # 짝수 번호는 어두운 폐가, 홀수 번호는 밝은 진료 사물
            if int(sid.split("_")[-1]) % 2 == 0:
                return _solid(dest, (45, 42, 40))
            return _jpeg(dest, seed=abs(hash(sid)) % 89)

        board = {"title": TITLE + " " + TOPIC}
        scenes = [{"text": "연 300회를 넘으면 301번째 진료부터 본인부담이 90%가 됩니다."}] * 3
        res = health_mod._money_build_pool(board, scenes, self.td, {"channelId": "moneycheck"},
                                           need=12, log=lambda *_: None, searcher=searcher,
                                           downloader=dl, skip_ids=set(), skip_urls=set())
        photos = res["photos"]
        self.assertTrue(photos)
        for ph in photos:
            self.assertGreaterEqual(ph["brightness"], pool_mod.MONEY_MIN_LUMA, ph.get("title"))
            self.assertLessEqual(ph["darkRatio"], pool_mod.MONEY_MAX_DARK_RATIO, ph.get("title"))
            self.assertTrue(os.path.isfile(ph["path"]))

    def test_abandoned_scene_rejected_inside_collect_pool(self):
        cands = [_cand("ab1", "bright hospital corridor",
                       title="abandoned hospital ward",
                       tags="abandoned, hospital, ward, sickroom, gurney, bed, stretcher"),
                 _cand("good1", "bright hospital corridor", title="bright hospital corridor photo",
                       tags="hospital corridor clean bright")]

        def searcher(q, s, limit=10, page=1):
            return [dict(c) for c in cands]

        def dl(u, dest):
            return _jpeg(dest, seed=5)

        res = pool_mod.collect_pool(["bright hospital corridor"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5, per_keyword=5,
                                    max_photos=5, min_luma=pool_mod.MONEY_MIN_LUMA,
                                    max_dark_ratio=pool_mod.MONEY_MAX_DARK_RATIO)
        self.assertEqual([p["id"] for p in res["photos"]], ["good1"])
        self.assertGreaterEqual(res["stats"]["rejected"]["bad"], 1)


# ------------------------------------------------------------------ ④ 쇼핑카트·트롤리·슈퍼마켓 감점
class ShoppingPenaltyTest(unittest.TestCase):
    CART_TITLE = "shopping-cart, coin, receipt, expense, budget, payment, retail"
    CART_TAGS = ("shopping-cart, coin, receipt, expense, budget, payment, retail, purchase, finance, "
                 "money, cart, trolley, supermarket")

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2393shop_")
        self.cart = _jpeg(os.path.join(self.td, "cart.jpg"), seed=1)
        self.receipt = _jpeg(os.path.join(self.td, "receipt.jpg"), seed=2)
        self.steth = _jpeg(os.path.join(self.td, "steth.jpg"), seed=3)
        self.cal = _jpeg(os.path.join(self.td, "cal.jpg"), seed=4)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_shopping_scene_detected(self):
        self.assertTrue(pool_mod._shopping_scene({"title": self.CART_TITLE, "tags": self.CART_TAGS}))
        self.assertTrue(pool_mod._shopping_scene({"title": "shopping trolley in supermarket", "tags": ""}))
        self.assertFalse(pool_mod._shopping_scene({"title": "medical bill receipt on desk", "tags": "receipt, bill"}))
        self.assertFalse(pool_mod._shopping_scene({"title": "stethoscope on desk", "tags": "stethoscope"}))

    def test_shopping_cart_loses_thumbnail_to_clean_medical_photo(self):
        # 2027-01-02 v2.3.92 썸네일 = 유로화 동전 쇼핑카트(medical bill receipt 검색). 이제는 밀려난다.
        raw = [
            {"path": self.cart, "query": "medical bill receipt",
             "title": self.CART_TITLE, "tags": self.CART_TAGS},
            {"path": self.receipt, "query": "medical bill receipt",
             "title": "medical bill receipt on desk", "tags": "medical bill receipt desk paper"},
        ]
        got = pool_mod.pick_thumbnail_photo(raw, title=TITLE, topic=TOPIC)
        self.assertEqual(got, self.receipt)

    def test_same_query_stethoscope_and_receipt_beat_shopping_cart(self):
        raw = [
            {"path": self.cart, "query": "medical bill receipt",
             "title": self.CART_TITLE, "tags": self.CART_TAGS},
            {"path": self.steth, "query": "white stethoscope desk",
             "title": "stethoscope on white desk", "tags": "stethoscope medical hospital"},
        ]
        got = pool_mod.pick_thumbnail_photo(raw, title=TITLE, topic=TOPIC)
        self.assertEqual(got, self.steth)

    def test_only_shopping_cart_photos_return_empty(self):
        raw = [
            {"path": self.cart, "query": "medical bill receipt",
             "title": self.CART_TITLE, "tags": self.CART_TAGS},
            {"path": self.cart, "query": "grocery shopping",
             "title": "shopping trolley supermarket", "tags": "supermarket trolley cart"},
        ]
        self.assertEqual(pool_mod.pick_thumbnail_photo(raw, title=TITLE, topic=TOPIC), "")

    def test_money_pick_index_demotes_shopping_cart(self):
        pool = [
            {"keyword": "medical bill receipt", "title": self.CART_TITLE, "tags": self.CART_TAGS},
            {"keyword": "receipt", "title": "receipt on desk", "tags": "receipt bill"},
            {"keyword": "bright hospital corridor", "title": "bright hospital corridor",
             "tags": "hospital corridor clean"},
        ]
        text = "진료비 영수증을 확인하세요"
        idx = health_mod._money_pick_index(pool, {}, -1, text)
        self.assertNotEqual(idx, 0)          # 쇼핑카트는 감점돼서 먼저 뽑히지 않는다
        # 다른 사진을 다 쓴 뒤에만 쇼핑카트가 남는다
        used = {1: 1, 2: 1}
        self.assertEqual(health_mod._money_pick_index(pool, used, -1, text), 0)

    def test_pool_with_shopping_cart_first_still_picks_clean_photo(self):
        pool = [{"keyword": "medical bill receipt", "title": self.CART_TITLE, "tags": self.CART_TAGS},
                {"keyword": "receipt", "title": "receipt on desk", "tags": "receipt bill"}]
        self.assertEqual(health_mod._money_pick_index(pool, {}, -1, "영수증 진료비"), 1)


# ------------------------------------------------------------------ ⑤ 검색어 정책 (밝고 깔끔한 톤 우선)
class KeywordPolicyV2393Test(unittest.TestCase):
    def test_keywords_prefer_bright_clean_modern_medical_objects(self):
        kws = pool_mod.episode_keywords(TITLE + " " + TOPIC, [], limit=15)
        self.assertGreaterEqual(len(kws), 10)
        for k in ("bright hospital corridor", "clean clinic waiting room", "medical bill receipt",
                  "prescription paper", "white stethoscope desk", "modern hospital building",
                  "blood pressure monitor"):
            self.assertIn(k, kws)
        for k in kws:
            self.assertLessEqual(len(k.split()), 4, k)
        # 폐병원 사진이 잡히던 예전 검색어 · 밴드 이름과 겹치는 medicine cabinet 은 없다
        allk = pool_mod.episode_keywords(TITLE + " " + TOPIC, [], limit=60)
        for old in ("hospital corridor", "clinic waiting room", "stethoscope desk",
                    "hospital building exterior", "medical thermometer", "medicine cabinet",
                    "pharmacy shelves"):
            self.assertNotIn(old, allk)
        # 밝고 깔끔한 수식어가 검색어 앞쪽에 온다
        front = " ".join(kws[:8])
        self.assertRegex(front, r"\b(bright|clean|white|modern)\b")

    def test_strong_keywords_include_new_medical_queries(self):
        strong = pool_mod.strong_keywords(TOPIC, [])
        for k in ("bright hospital corridor", "clean clinic waiting room", "white stethoscope desk",
                  "modern hospital building", "digital thermometer", "medical bill receipt"):
            self.assertIn(k, strong)
        # 사람 검색어는 여전히 korean/asian
        for q in strong:
            if set(re.findall(r"[a-z]+", q)) & pool_mod._PEOPLE_TOKENS:
                self.assertTrue(set(re.findall(r"[a-z]+", q)) & pool_mod._ASIAN_TOKENS, q)


# ------------------------------------------------------------------ ⑥ 사물 검색어의 사물 사진 허용 (doctor 태그 용서)
class ObjectQueryTest(unittest.TestCase):
    STETH = {"title": "stethoscope on white desk",
             "tags": "doctor, medical, healthcare, laptop, keyboard, desk, workspace, stethoscope, "
                     "clinic, professional, diagnosis",
             "description": ""}

    def test_object_words_detected(self):
        self.assertTrue(pool_mod._object_query("white stethoscope desk"))
        self.assertTrue(pool_mod._object_query("medical bill receipt"))
        self.assertFalse(pool_mod._object_query("asian doctor patient"))
        self.assertFalse(pool_mod._object_query(""))

    def test_object_photo_with_doctor_tag_allowed_only_for_object_query(self):
        # 검색어가 사물이면 doctor·diagnosis 태그가 있어도 청진기 사진은 통과
        self.assertFalse(pool_mod._bad_scene(self.STETH, "white stethoscope desk"))
        self.assertFalse(pool_mod._cand_bad(self.STETH, "white stethoscope desk"))
        # 검색어 없이(썸네일·기본 검사)는 예전처럼 사람 태그를 막는다
        self.assertTrue(pool_mod._bad_scene(self.STETH))

    def test_consultation_scene_blocked_even_for_object_query(self):
        consult = {"title": "doctor and patient consultation at clinic",
                   "tags": "doctor, patient, consultation, clinic, healthcare, medical, talking, smile",
                   "description": ""}
        self.assertTrue(pool_mod._cand_bad(consult, "white stethoscope desk"))
        # 사물 검색어라도 서양인 상담·대화 낱말이 있으면 막는다
        self.assertTrue(pool_mod._bad_scene(consult, "medical bill receipt"))

    def test_people_query_still_requires_asian(self):
        western = {"title": "doctor patient consultation clinic", "description": "",
                   "tags": "doctor, patient, consultation, clinic, medical"}
        korean = {"title": "korean doctor patient in seoul clinic", "description": "",
                  "tags": "korean doctor patient asian"}
        self.assertTrue(pool_mod._cand_bad(western, "asian doctor patient"))
        self.assertFalse(pool_mod._cand_bad(korean, "asian doctor patient"))

    def test_corridor_with_staff_tags_stays_blocked(self):
        staff = {"title": "hospital corridor", "description": "",
                 "tags": "hospital, corridor, doctor, nurse, healthcare, medical, clinic, staff, team, "
                         "window, hallway"}
        self.assertTrue(pool_mod._bad_scene(staff, "bright hospital corridor"))
        clean = {"title": "hospital corridor", "description": "",
                 "tags": "hospital, corridor, hallway, clinic, healthcare, medical, interior, empty, "
                         "clean, door, floor"}
        self.assertFalse(pool_mod._bad_scene(clean, "bright hospital corridor"))


# ------------------------------------------------------------------ ⑦ 버전 계약
class VersionContractTest(unittest.TestCase):
    def test_version_bumped_and_notes(self):
        from engine import version as version_mod
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 93))
        notes = _read("version.json")
        self.assertIn('"version": "%s"' % cur, notes)
        self.assertIn("2.3.93", notes)


if __name__ == "__main__":
    unittest.main()
