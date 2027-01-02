# -*- coding: utf-8 -*-
"""v2.3.91 — 🧹 머니체크 실사 재료 오염 수리: 노란 알약·서류 창고 썸네일·중복 돼지저금통 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2391 -v

2027-01-02 성재님 선택 1️⃣ — 머니체크 TV 기초연금 편 v2.3.90(`auto270102-101051-313`)이
`자체 검수 주제 오매칭 — 서류 창고/물류 선반 배경` 으로 업로드 차단됐고, 콘택트시트에는
5번 칸 노란 알약 통 · 1번·9번 칸 핑크 돼지저금통 중복이 섞였다. 원인과 수리:

  ① `photo_pool.MONEY_VISUAL_KEYWORDS` 의 1글자 키 "약" 이 대본의 "만약" 안에서도 맞아
     pharmacy·medicine 키워드가 붙었고, `MONEY_DEFAULT_KEYWORDS` 에는 pharmacy 가 기본으로 들어 있었다
     → 1글자 키 "약" 제거(약국·복용·처방·투약만) · 기본 키워드 pharmacy 제거(bank building)
  ② "documents desk"/"paperwork" 검색이 끌어온 'archive, storage, document, box, shelf…' 사진이
     풀에 섞였고, 썸네일 배경을 화면 점수(선명도·가로형)만으로 골라 그 서류 창고 사진이 배경이 됐다
     → `_BAD_SCENE_WORDS` 로 서류 창고·물류 선반 사진을 풀에서 거절 · 머니체크 썸네일은
       `pick_thumbnail_photo` 로 주제에 걸린 시각 키워드 사진을 우선 고른다
  ③ 풀 32장으로 실사 49컷을 채우느라 `_money_pick_index` 가 바닥 뒤 사진을 재사용해
     핑크 돼지저금통이 두 번 나왔다 → 한 번 쓴 사진은 재사용하지 않고(-1 → 문장 도표),
     풀이 need 보다 적으면 남은 시각 키워드로 2차 수집(`_money_build_pool`)
  ④ 이전 편에서 이미 쓴 Pixabay 동영상 클립 3컷이 그대로 재사용됐다 → `skip_urls` 의 동영상 URL 도 회피
  ⑤ 같은 자산이 id·url·sha1 세 키로 세 번 세어져 '중복 51건'(=17컷×3)으로 부풀려졌다
     → `media_dedupe_report` 는 컷 단위로 한 번만 센다
"""
import io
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

from engine import health as health_mod          # noqa: E402
from engine import photo_pool as pool_mod        # noqa: E402
from engine import quality_guard as qg_mod       # noqa: E402

TOPIC = ("2027년 4월부터 바뀌는 기초연금 A vs B (현행 vs 2027년 3구간 차등지급): "
         "하위 0~30% 월 최대 38만 원·30~45% 35만 9천 원·45~70% 35만 원, "
         "하위 45% 이하 부부감액 20%→10%(0~30% 부부 +12만 4천 원)")


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _jpeg(path, size=(1280, 720), base=(170, 160, 150), seed=0):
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


def _cand(sid, query, title="", source="pixabay"):
    return {"id": str(sid), "url": "https://img.example/%s.jpg" % sid,
            "title": title or ("%s photo %s" % (query, sid)), "tags": query,
            "description": "", "creator": "tester", "license": "CC BY 4.0",
            "source": source, "page": "https://example/x", "width": 1600, "height": 900}


# ------------------------------------------------------------------ ① 노란 알약 키워드 누수
class PillKeywordTest(unittest.TestCase):
    SCRIPT = ("2027년 4월부터 기초연금이 3구간으로 나뉩니다. 만약 예적금 1억 원을 그대로 쥐고 있으면 "
              "월 33만 원의 소득이 잡힙니다. 부부 감액은 10%로 줄고 통장에 매달 25일 입금됩니다.")

    def test_만약_속_약_does_not_add_pharmacy(self):
        kws = pool_mod.episode_keywords(TOPIC, [self.SCRIPT], limit=15)
        self.assertNotIn("pharmacy", kws)
        self.assertNotIn("medicine", kws)

    def test_default_keywords_have_no_pharmacy(self):
        self.assertNotIn("pharmacy", pool_mod.MONEY_DEFAULT_KEYWORDS)
        self.assertNotIn("medicine", pool_mod.MONEY_DEFAULT_KEYWORDS)
        # v2.3.92 — 기본 키워드에서 고층 금융 빌딩(bank building)을 뺐다 (프랑크푸르트 ECB 빌딩 사고)
        self.assertNotIn("bank building", pool_mod.MONEY_DEFAULT_KEYWORDS)
        self.assertIn("credit card", pool_mod.MONEY_DEFAULT_KEYWORDS)
        kws = pool_mod.episode_keywords("", [], limit=15)
        self.assertNotIn("pharmacy", kws)

    def test_약국_is_still_a_pharmacy_topic(self):
        kws = pool_mod.episode_keywords("약국에서 받는 처방전 복약 상담", [], limit=15)
        self.assertIn("pharmacy", kws)

    def test_won_amount_still_adds_money_keywords(self):
        # 금액 "원" 키워드는 그대로 — "만약"의 "약" 만 문제였다
        kws = pool_mod.episode_keywords("매달 38만 원을 지급합니다", [], limit=15)
        self.assertIn("korean won", kws)
        kws2 = pool_mod.episode_keywords("만약 통장 잔고가 부족하면", [], limit=15)
        self.assertNotIn("pharmacy", kws2)
        self.assertIn("bankbook", kws2)

    def test_strong_keywords_excludes_defaults_and_pills(self):
        strong = pool_mod.strong_keywords(TOPIC, [self.SCRIPT])
        self.assertIn("pension paperwork", strong)
        self.assertIn("bankbook", strong)
        self.assertNotIn("pharmacy", strong)
        self.assertNotIn("medicine", strong)


# ------------------------------------------------------------------ ② 서류 창고 · 썸네일 배경
class WarehouseThumbnailTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2391thumb_")
        self.warehouse = _jpeg(os.path.join(self.td, "w.jpg"), seed=1)
        self.bankbook = _jpeg(os.path.join(self.td, "b.jpg"), seed=2)
        self.couple = _jpeg(os.path.join(self.td, "c.jpg"), seed=3)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_warehouse_candidate_is_rejected(self):
        rec = {"title": "archive, storage, document, folder, box, shelf, filing, record, binder, warehouse",
               "tags": "archive storage shelf", "description": ""}
        self.assertTrue(pool_mod._bad_scene(rec))
        self.assertTrue(pool_mod._cand_bad(rec))
        ok = {"title": "bankbook on wooden desk", "tags": "bankbook bank savings", "description": ""}
        self.assertFalse(pool_mod._bad_scene(ok))

    def test_collect_pool_skips_warehouse_photo(self):
        def searcher(q, s, limit=10, page=1):
            return [_cand("w1", q, title="archive storage document folder box shelf warehouse"),
                    _cand("ok1", q, title="bankbook on desk"), _cand("ok2", q, title="calculator on desk")]

        def dl(u, dest):
            sid = re.search(r"/(\w+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 97)

        res = pool_mod.collect_pool(["documents desk"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5,
                                    per_keyword=3, max_photos=5)
        ids = [p["id"] for p in res["photos"]]
        self.assertNotIn("w1", ids)
        self.assertIn("ok1", ids)
        self.assertGreaterEqual(res["stats"]["rejected"]["bad"], 1)

    def test_pick_thumbnail_photo_skips_warehouse_and_prefers_topic(self):
        raw = [
            {"path": self.warehouse, "query": "documents desk", "tags": "archive, storage, shelf, warehouse"},
            {"path": self.bankbook, "query": "bankbook", "tags": "bankbook savings account"},
            {"path": self.couple, "query": "senior couple", "tags": "senior couple home"},
        ]
        got = pool_mod.pick_thumbnail_photo(raw, title="2027년 기초연금 3구간 개편", topic=TOPIC)
        self.assertNotEqual(got, self.warehouse)
        self.assertIn(got, (self.bankbook, self.couple))

    def test_pick_thumbnail_photo_returns_empty_when_only_warehouse(self):
        raw = [{"path": self.warehouse, "query": "documents desk",
                "tags": "archive, storage, shelf, warehouse"}]
        self.assertEqual(pool_mod.pick_thumbnail_photo(raw, title="기초연금", topic=TOPIC), "")

    def test_server_moneycheck_uses_topic_thumbnail_picker(self):
        src = _read("서버.py")
        self.assertIn("pick_thumbnail_photo", src)
        self.assertIn("formats_mod.is_moneycheck(_fmt)", src)


# ------------------------------------------------------------------ ③ 같은 편 재사용 금지 + 2차 수집
class NoReuseTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2391pool_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_money_pick_index_returns_minus_one_when_exhausted(self):
        pool = [{"keyword": "bankbook", "id": "a"}, {"keyword": "receipt", "id": "b"}]
        used, prev = {}, -1
        got = []
        for _ in range(2):
            i = health_mod._money_pick_index(pool, used, prev, "통장 잔고")
            self.assertGreaterEqual(i, 0)
            used[i] = 1
            prev = i
            got.append(i)
        self.assertEqual(sorted(got), [0, 1])
        # 바닥 — 재사용하지 않고 -1 (부르는 쪽이 문장 도표로 바꾼다)
        self.assertEqual(health_mod._money_pick_index(pool, used, prev, "통장 잔고"), -1)

    def test_money_build_pool_second_pass_reaches_need(self):
        # 1차 15개 키워드에서는 키워드당 1장만 주고, 남은 키워드(2차)에서는 4장씩 준다
        first15 = set(pool_mod.episode_keywords(TOPIC, [], limit=pool_mod.KEYWORD_COUNT))
        seq = {"n": 0}

        def searcher(q, s, limit=10, page=1):
            seq["n"] += 1
            n = 1 if q in first15 else 5
            return [_cand("p%s_%d_%d" % (re.sub(r"\W+", "", q)[:6], seq["n"], k), q)
                    for k in range(n)]

        def dl(u, dest):
            sid = re.search(r"/(p[^/]+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 97)

        board = {"title": TOPIC}
        scenes = [{"text": "통장에 매달 25일 기초연금이 입금됩니다."}] * 3
        res = health_mod._money_build_pool(board, scenes, self.td, {"channelId": "moneycheck"},
                                           need=20, log=lambda *_: None, searcher=searcher,
                                           downloader=dl, skip_ids=set(), skip_urls=set())
        self.assertGreaterEqual(len(res["photos"]), 20)
        self.assertEqual(len({p["id"] for p in res["photos"]}), len(res["photos"]))
        self.assertGreater(res["stats"]["searched"], 15)      # 2차 수집이 실제로 돌았다
        self.assertGreater(res["stats"]["keywords"], 15)

    def test_merge_pool_sums_stats_and_dedupes_keywords(self):
        a = {"photos": [{"id": 1}], "keywords": ["a", "b"],
             "stats": {"searched": 2, "candidates": 5, "downloaded": 3, "accepted": 1,
                       "rejected": {"used": 1, "bad": 1}, "perKeyword": {"a": 1}, "keywords": 2,
                       "total": 1}}
        b = {"photos": [{"id": 2}], "keywords": ["b", "c"],
             "stats": {"searched": 2, "candidates": 4, "downloaded": 2, "accepted": 1,
                       "rejected": {"used": 0, "bad": 2}, "perKeyword": {"c": 1}, "keywords": 2,
                       "total": 1}}
        m = health_mod._money_merge_pool(a, b)
        self.assertEqual(len(m["photos"]), 2)
        self.assertEqual(m["keywords"], ["a", "b", "c"])
        self.assertEqual(m["stats"]["searched"], 4)
        self.assertEqual(m["stats"]["rejected"]["bad"], 3)
        self.assertEqual(m["stats"]["perKeyword"]["c"], 1)
        self.assertEqual(m["stats"]["total"], 2)


# ------------------------------------------------------------------ ④ 이전 편 동영상 클립 재사용
class PrevVideoSkipTest(unittest.TestCase):
    def test_expand_cuts_seeds_used_videos_from_skip_urls(self):
        src = _read("engine/health.py")
        self.assertIn('"/video/" in _su', src)
        self.assertIn("used_videos.add(_su)", src)
        self.assertIn("v_url.strip().lower() in before_urls", src)


# ------------------------------------------------------------------ ⑤ 중복 건수 = 컷 단위
class DedupeCountTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2391dedupe_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _rec(self, cut, sid, path, url=None, scene=0):
        return {"cut_no": cut, "scene": scene, "asset_id": sid, "photo_id": sid,
                "photo_url": url or ("https://img.example/%s.jpg" % sid), "photo_path": path,
                "asset_kind": "photo"}

    def test_duplicate_counted_once_per_cut(self):
        a = _jpeg(os.path.join(self.td, "a.jpg"), seed=11)
        recs = [self._rec(1, "111", a), self._rec(2, "222", _jpeg(os.path.join(self.td, "b.jpg"), seed=12)),
                self._rec(3, "111", a)]
        rep = qg_mod.media_dedupe_report(recs)
        self.assertEqual(rep["dupCount"], 1)          # id·url·sha1 세 키여도 컷 하나 = 1건
        self.assertEqual(rep["duplicates"][0]["cut"], 3)
        self.assertEqual(rep["duplicates"][0]["first"], 1)

    def test_reuse_counted_once_per_cut(self):
        a = _jpeg(os.path.join(self.td, "a.jpg"), seed=13)
        recs = [self._rec(1, "777", a, url="https://cdn.pixabay.com/video/2026/10/22/384390_small.mp4",
                          scene=20)]
        rep = qg_mod.media_dedupe_report(recs, used_keys={
            "id:777", "url:https://cdn.pixabay.com/video/2026/10/22/384390_small.mp4"})
        self.assertEqual(rep["reuseCount"], 1)
        self.assertEqual(rep["reused"][0]["cut"], 1)

    def test_multiple_duplicate_cuts_still_counted(self):
        a = _jpeg(os.path.join(self.td, "a.jpg"), seed=14)
        b = _jpeg(os.path.join(self.td, "b.jpg"), seed=15)
        recs = [self._rec(1, "1", a), self._rec(2, "2", b), self._rec(3, "1", a), self._rec(4, "2", b)]
        rep = qg_mod.media_dedupe_report(recs)
        self.assertEqual(rep["dupCount"], 2)
        self.assertEqual(sorted(x["cut"] for x in rep["duplicates"]), [3, 4])


# ------------------------------------------------------------------ 버전 계약
class VersionContractTest(unittest.TestCase):
    def test_version_bumped_and_notes(self):
        # v2.3.92 — 버전이 올라가도 통과하도록 '이상'으로 검사(예전 판도 같은 방식)
        from engine import version as version_mod
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 91))
        notes = _read("version.json")
        self.assertIn('"version": "%s"' % cur, notes)
        self.assertIn("2.3.91", notes)


# ------------------------------------------------------------------ ⑥ 원격 썸네일 교체 (video_thumbnail)
class VideoThumbnailCommandTest(unittest.TestCase):
    def test_normalize_keeps_video_id_and_image_url(self):
        from engine import remote_cmd as rc
        raw = {"id": "2027-01-02-thumb-fix", "kind": "video_thumbnail", "approved": True,
               "videoId": "pSVoBZWQ7oA", "channelId": "moneycheck",
               "imageUrl": "https://raw.githubusercontent.com/lsj1266/history-maker/cmd/sync/thumb.jpg"}
        cmd = rc.normalize(raw)
        self.assertEqual(cmd["kind"], "video_thumbnail")
        self.assertTrue(cmd["supported"])
        self.assertTrue(cmd["approved"])
        self.assertEqual(cmd["videoId"], "pSVoBZWQ7oA")
        self.assertIn("sync/thumb.jpg", cmd["imageUrl"])
        self.assertIn("pSVoBZWQ7oA", rc.command_label(cmd))
        # 별칭도 같은 kind 로
        self.assertEqual(rc.normalize({"id": "x", "kind": "set_thumbnail"})["kind"], "video_thumbnail")

    def test_server_wired_to_thumbnails_set(self):
        srv = _read("서버.py")
        self.assertIn('kind == "video_thumbnail"', srv)
        self.assertIn("def _remote_video_thumbnail_task(cmd):", srv)
        self.assertIn("yt_mod.set_thumbnail(vid, tmp, token=token)", srv)
        self.assertIn("imageUrl", srv)


if __name__ == "__main__":
    unittest.main()
