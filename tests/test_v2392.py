# -*- coding: utf-8 -*-
"""v2.3.92 — 🏥 머니체크 TV 외래진료 편 재제작 수리: 신비한 건축사전 톤 · 얼굴 없는 사물 실사 · Gemini Charon 준비 (0원).

    python -m unittest tests.test_v2392 -v

2027-01-02 성재님 — 머니체크 TV 외래진료 300회 편 v2.3.91(`auto270102-152728-342`)이
자체 검수에서 막혔다:
  · 썸네일 배경 = 프랑크푸르트 ECB 고층 금융 빌딩
  · 대표 장면(03/66) = 공구·드릴·드라이버
  · 실사 17컷(26%) · 도표 47컷(71%) · 같은 레이아웃 연속 9컷 · 같은 사진 2컷 중복
  · 설명란·검수보고에 건강 모드 잔재(의학적 진단 문구 · ko-KR-InJoonNeural · 알고보면 TV 라벨)
그리고 성재님 지적:
  · "딱이목소리가좋아" → `_sJoO3hhTF4` 와 같은 **Gemini Charon**(voiceEngine gemini · 0원)으로 재제작
  · "외국인이 서로 상담하는건 이상하지" → 서양인 상담·대화 스톡 사진 완전 배제 (korean/asian 만)
  · "신비한건축사진같이 만들자" → 밝은 오프화이트/슬레이트 바탕 + 모눈/치수선 · 그림자 카드 ·
    얼굴 없는 고화질 사물·환경 실사 + 다채로운 도해(체크리스트·번호 목록·단계 흐름도·막대·꺾은선)

이 시험은 그 정책(검색어 · 차단 필터 · 썸네일 잠금 · 실사 60% 배분 · 도표 구도 제한 · 라이트 테마 ·
고지/검수보고 표기)을 검증한다.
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
from engine import share as share_mod            # noqa: E402
from engine import visual_mix as vm_mod          # noqa: E402
from engine import media_ledger as ledger_mod    # noqa: E402

TOPIC = ("2027년 1월부터 외래진료 연 300회 초과 시 301번째 진료부터 본인부담 90%(종전 365회): "
         "의원 3만원 진료 9,000→27,000원, 18세 미만 아동·임산부·산정특례·중증장애인 제외, "
         "약국·투약일수·건강검진은 횟수 미포함, 90% 부담분은 본인부담상한제 환급 제외")
TITLE = "2027년 병원비 3배 폭탄? 연 300회 넘으면 90% 냅니다"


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


def _cand(sid, query, title=None, tags=None, source="pixabay"):
    return {"id": str(sid), "url": "https://img.example/%s.jpg" % sid,
            "title": title or ("%s photo %s" % (query, sid)), "tags": (query if tags is None else tags),
            "description": "", "creator": "tester", "license": "CC BY 4.0",
            "source": source, "page": "https://example/x", "width": 1600, "height": 900}


# ------------------------------------------------------------------ ① 검색어 정책 (얼굴 없는 사물 우선 · korean/asian)
class KeywordPolicyTest(unittest.TestCase):
    def test_outpatient_kws_are_faceless_medical_objects_first(self):
        kws = pool_mod.episode_keywords(TITLE + " " + TOPIC, [], limit=15)
        self.assertGreaterEqual(len(kws), 10)
        self.assertLessEqual(len(kws), 15)
        # v2.3.93 — 검색어가 bright·clean·white·modern 톤으로 바뀌었다(폐병원 사진 차단 + 밝은 사물 우선)
        for k in ("bright hospital corridor", "medical bill receipt", "prescription paper", "white stethoscope desk",
                  "modern hospital building", "clean clinic waiting room", "blood pressure monitor"):
            self.assertIn(k, kws)
        # 의료 사물 키워드가 생활경제 기본 키워드보다 앞에 온다
        self.assertLess(kws.index("bright hospital corridor"), kws.index("calculator") if "calculator" in kws else 99)
        for k in kws:
            self.assertLessEqual(len(k.split()), 4, k)

    def test_people_queries_always_carry_korean_or_asian(self):
        q = pool_mod.asian_query("doctor patient")
        self.assertTrue(q.startswith("asian "))
        self.assertEqual(pool_mod.asian_query("senior couple"), "asian senior couple")
        self.assertEqual(pool_mod.asian_query("korean doctor"), "korean doctor")
        strong = pool_mod.strong_keywords(TOPIC, [])
        self.assertIn("asian doctor patient", strong)
        self.assertIn("asian nurse", strong)
        self.assertIn("korean doctor", strong)
        # "asian" 이 이미 붙은 검색어는 그대로
        for q in strong:
            if set(re.findall(r"[a-z]+", q)) & pool_mod._PEOPLE_TOKENS:
                self.assertTrue(set(re.findall(r"[a-z]+", q)) & pool_mod._ASIAN_TOKENS, q)

    def test_defaults_have_no_people_or_finance_tower(self):
        for q in pool_mod.MONEY_DEFAULT_KEYWORDS:
            self.assertNotIn(q, ("bank building", "senior couple", "consultation desk", "consulting"))
            toks = set(re.findall(r"[a-z]+", q))
            self.assertFalse(toks & pool_mod._PEOPLE_TOKENS, q)
        self.assertEqual(pool_mod.MONEY_DEFAULT_KEYWORDS[:3], ("bankbook", "receipt", "calculator"))

    def test_couple_keyword_is_asian_couple(self):
        kws = pool_mod.episode_keywords("기초연금 부부감액", ["부부가 함께 받습니다"])
        self.assertIn("asian senior couple", kws)
        self.assertNotIn("senior couple", kws)


# ------------------------------------------------------------------ ② 실패 컷 완전 차단 (_bad_scene)
class BadSceneTest(unittest.TestCase):
    def _rec(self, title, tags=""):
        return {"title": title, "tags": tags, "description": ""}

    def test_tools_are_blocked(self):
        for t in ("cordless drill on workbench", "screwdriver and wrench set", "hammer toolbox workshop",
                  "power tools in a workshop"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)
        self.assertFalse(pool_mod._bad_scene(self._rec("stethoscope on a wooden desk")))

    def test_finance_tower_is_blocked(self):
        for t in ("european central bank frankfurt skyscraper",
                  "glass office building financial district skyline",
                  "billboard on an office tower"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)
        self.assertFalse(pool_mod._bad_scene(self._rec("hospital building exterior entrance sign")))

    def test_fishing_is_blocked(self):
        for t in ("angler with fishing rod at lake", "fly fishing river"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)

    def test_english_infographic_cards_are_blocked(self):
        for t in ("infographic template with icons", "why who what when question marks card"):
            self.assertTrue(pool_mod._bad_scene(self._rec(t)), t)

    def test_western_consultation_blocked_korean_allowed(self):
        western = self._rec("doctor, patient, healthcare, hospital, clinic, medical, consultation, "
                            "support, care")
        self.assertTrue(pool_mod._bad_scene(western))
        self.assertTrue(pool_mod._bad_scene(self._rec("senior couple smiling at home")))
        korean = self._rec("korean doctor patient in seoul clinic", "korean doctor patient asian")
        self.assertFalse(pool_mod._bad_scene(korean))
        self.assertFalse(pool_mod._bad_scene(self._rec("prescription paper and medical bill on desk",
                                                       "prescription medical bill")))

    def test_collect_pool_rejects_failed_scenes_and_keeps_objects(self):
        td = tempfile.mkdtemp(prefix="hm2392bad_")
        try:
            cands = [
                _cand("drill1", "hospital", title="cordless drill screwdriver workshop"),
                _cand("ecb1", "hospital", title="european central bank skyscraper frankfurt"),
                _cand("fish1", "hospital", title="fishing rod angler"),
                _cand("info1", "hospital", title="infographic why who what when"),
                _cand("doc1", "hospital", title="doctor patient medical consultation clinic"),
                _cand("good1", "hospital", title="hospital corridor photo"),
                _cand("good2", "hospital", title="stethoscope on desk photo"),
            ]

            def searcher(q, s, limit=10, page=1):
                return [dict(c) for c in cands]

            def dl(u, dest):
                sid = re.search(r"/(\w+)\.jpg", u).group(1)
                return _jpeg(dest, seed=abs(hash(sid)) % 97)

            res = pool_mod.collect_pool(["hospital"], settings={}, out_dir=td,
                                        searcher=searcher, downloader=dl, target=5,
                                        per_keyword=5, max_photos=5)
            ids = [p["id"] for p in res["photos"]]
            self.assertEqual(sorted(ids), ["good1", "good2"])
            self.assertGreaterEqual(res["stats"]["rejected"]["bad"], 5)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ ③ 썸네일 주제 일치 잠금
class ThumbnailLockTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2392th_")
        self.good = _jpeg(os.path.join(self.td, "receipt.jpg"), seed=1)
        self.tower = _jpeg(os.path.join(self.td, "tower.jpg"), seed=2)
        self.tool = _jpeg(os.path.join(self.td, "tool.jpg"), seed=3)
        self.western = _jpeg(os.path.join(self.td, "doc.jpg"), seed=4)
        self.calc = _jpeg(os.path.join(self.td, "calc.jpg"), seed=5)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_tower_tool_western_consult_never_thumbnail(self):
        raw = [
            {"path": self.tower, "query": "medical bill receipt", "title": "frankfurt skyscraper central bank",
             "tags": "skyscraper bank"},
            {"path": self.tool, "query": "stethoscope desk", "title": "drill screwdriver toolbox",
             "tags": "drill tool"},
            {"path": self.western, "query": "asian doctor patient",
             "title": "doctor patient consultation clinic", "tags": "doctor patient consultation"},
            {"path": self.good, "query": "medical bill receipt", "title": "medical bill receipt on desk",
             "tags": "medical bill receipt"},
        ]
        got = pool_mod.pick_thumbnail_photo(raw, title=TITLE, topic=TOPIC)
        self.assertEqual(got, self.good)

    def test_returns_empty_when_only_bad_and_default_does_not_beat_topic(self):
        raw = [{"path": self.tower, "query": "medical bill receipt",
                "title": "skyscraper office building", "tags": "skyscraper"},
               {"path": self.western, "query": "hospital corridor",
                "title": "doctor patient consultation", "tags": "doctor patient"}]
        self.assertEqual(pool_mod.pick_thumbnail_photo(raw, title=TITLE, topic=TOPIC), "")
        raw2 = [{"path": self.calc, "query": "calculator", "title": "calculator on desk",
                 "tags": "calculator"},
                {"path": self.good, "query": "medical bill receipt", "title": "medical bill receipt on desk",
                 "tags": "medical bill receipt"}]
        got = pool_mod.pick_thumbnail_photo(raw2, title=TITLE, topic=TOPIC)
        self.assertEqual(got, self.good)          # 주제 핵심 키워드 사진이 기본 키워드 사진을 이긴다


# ------------------------------------------------------------------ ④ 실사 풀 여러 차수 수집 (파일 덮어쓰기 0)
class PoolPassTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2392pool_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_multi_pass_fills_need_with_distinct_files(self):
        # 키워드당 1장씩만 주는 검색기 → 한 차수(15개)로는 need 24 를 못 채워 다음 차수가 돈다
        seq = {"n": 0}

        def searcher(q, s, limit=10, page=1):
            seq["n"] += 1
            k = 1 if page == 1 else 2
            return [_cand("p%d_%d_%d" % (seq["n"], page, j), q) for j in range(k)]

        def dl(u, dest):
            sid = re.search(r"/(p[^\s/]+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 89)

        board = {"title": TITLE + " " + TOPIC}
        scenes = [{"text": "연 300회를 넘으면 301번째 진료부터 본인부담이 90%가 됩니다."}] * 3
        res = health_mod._money_build_pool(board, scenes, self.td, {"channelId": "moneycheck"},
                                           need=24, log=lambda *_: None, searcher=searcher,
                                           downloader=dl, skip_ids=set(), skip_urls=set())
        photos = res["photos"]
        self.assertGreaterEqual(len(photos), 24)
        # 차수마다 파일 이름 앞글자가 달라 서로 다른 파일을 가리킨다(같은 사진 2컷 중복의 원인 제거)
        paths = [p["path"] for p in photos]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertTrue(any(os.path.basename(p).startswith("pool2_") for p in paths))
        self.assertEqual(len({p["sha1"] for p in photos}), len(photos))

    def test_collect_pool_pages_second_page(self):
        seen = []

        def searcher(q, s, limit=10, page=1):
            seen.append(page)
            return [_cand("q%s%d" % (q[:3], page), q)]

        def dl(u, dest):
            sid = re.search(r"/(q\w+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 89)

        res = pool_mod.collect_pool(["hospital corridor"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5,
                                    per_keyword=5, max_photos=5, pages=2)
        self.assertEqual(seen, [1, 2])
        self.assertEqual(len(res["photos"]), 2)


# ------------------------------------------------------------------ ⑤ 실사 60% · 도표 구도 제한
class MoneyPlanTest(unittest.TestCase):
    def test_sentence_chart_layouts(self):
        txt = "연 300회를 넘으면 301번째부터 90%, 의원 3만 원은 27,000원, 약국은 횟수에서 빠집니다"
        for lay in ("checklist", "summary", "timeline"):
            sl = health_mod._sentence_chart_slide(txt, "slate", "", layout=lay)
            self.assertEqual(sl["type"], lay)
        self.assertEqual(health_mod._sentence_chart_slide(txt)["type"], "checklist")

    def test_limit_same_layout_max_run_three(self):
        specs = []
        for i in range(8):
            specs.append([{"kind": "diagram", "text": "연 300회를 넘으면 301번째부터 90% 부담입니다, 의원 3만 원은 27,000원입니다.",
                           "slide": {"type": "checklist", "title": "확인", "items": ["a", "b"], "theme": "slate"}}])
        rep = health_mod._money_limit_same_layout(specs)
        self.assertGreaterEqual(rep["changed"], 1)
        types = [sp[0]["slide"]["type"] for sp in specs]
        run, prev, mx = 0, "", 0
        for t in types:
            run = run + 1 if t == prev else 1
            prev = t
            mx = max(mx, run)
        self.assertLessEqual(mx, health_mod.MONEY_SAME_LAYOUT_MAX_RUN)

    def test_expand_cuts_moneycheck_60pct_real_photos_and_layout_cap(self):
        td = tempfile.mkdtemp(prefix="hm2392mc_")
        led = os.path.join(td, "ledger.json")
        try:
            n = 8
            t1 = ("2027년 1월부터 연간 외래진료 300회를 넘으면 301번째 진료부터 본인부담이 90%가 됩니다. "
                  "의원 3만 원 진료는 9,000원에서 27,000원이 됩니다.")
            t2 = ("18세 미만 아동과 임산부는 제외되고 약국 처방전과 투약일수는 횟수에 넣지 않습니다. "
                  "90% 부담분은 본인부담상한제 환급에서도 빠집니다.")
            narr, plan, scenes = [], [], []
            for i in range(n):
                d = 26.0
                sens = [{"text": t1, "start": 0.0, "end": 13.0}, {"text": t2, "start": 13.0, "end": 26.0}]
                narr.append({"text": t1 + " " + t2, "duration": d, "sentences": sens})
                plan.append({"image": "", "duration": round(d + 1.6, 3), "cues": []})
                scenes.append({"text": t1 + " " + t2})
            board = {"title": TITLE + " " + TOPIC, "preset": "squat", "theme": "ivory",
                     "slides": [], "fallback": False}
            kinds = ["hook", "big_number", "bar", "checklist"]
            for k in kinds:
                if k == "hook":
                    sl = {"type": "hook", "big": "300회", "title": "외래진료 상한", "sub": "", "theme": "dark"}
                elif k == "big_number":
                    sl = {"type": "big_number", "number": "90%", "label": "본인부담", "sub": "", "theme": "dark"}
                elif k == "bar":
                    sl = {"type": "bar", "title": "본인부담 비교", "unit": "원",
                          "items": [{"name": "현행", "value": 9000}, {"name": "개정", "value": 27000}]}
                else:
                    sl = {"type": "checklist", "title": "확인할 것",
                          "items": ["300회 확인", "301번째 90%", "제외 대상"]}
                board["slides"].append(sl)
            stills = health_mod.build_stills(board, n, td, log=lambda *_: None, photos=False,
                                             watermark="머니체크 TV", fmt="moneycheck")
            for i, scp in enumerate(plan):
                scp["image"] = stills[i]["path"]
            seq = {"n": 0}

            def fake_search(q, s, limit=10, page=1):
                seq["n"] += 1
                return [_cand("k%d_%d_%d" % (seq["n"], page, k), q) for k in range(6)]

            def fake_dl(u, dest, timeout=25):
                sid = re.search(r"/(k[\d_]+)\.jpg", u).group(1)
                return _jpeg(dest, seed=abs(hash(sid)) % 89)

            logs = []
            with mock.patch.object(ledger_mod, "default_path", return_value=led), \
                    mock.patch.object(health_mod, "download_photo", side_effect=fake_dl):
                cuts, cplan, info = health_mod.expand_cuts(
                    board, scenes, narr, plan, stills, td, gap=0.8,
                    log=logs.append, searcher=fake_search, downloader=fake_dl,
                    fmt="moneycheck", no_stock=True, watermark="머니체크 TV", videos=False,
                    settings={"channelId": "moneycheck"})
            vd = info.get("visualDiversity") or {}
            self.assertTrue(vd.get("totalCuts"))
            # 실사 60% 목표 달성 · 같은 레이아웃 연속 ≤ 3 · 글자 카드 ≤ 10% · 차단 없음
            self.assertGreaterEqual(vd.get("realPhotoRatio", 0), 0.60, vd.get("line"))
            self.assertLessEqual(vd.get("maxConsecutiveSameLayout", 9), 3, vd.get("line"))
            self.assertLessEqual(vd.get("textCardRatio", 1.0), 0.10 + 1e-9)
            self.assertFalse(vd.get("blocked"), vd.get("reasons"))
            self.assertGreaterEqual(vd.get("chartCount", 0), 1)
            # 한 편 같은 사진 0 (풀 차수 파일 덮어쓰기 결함 재발 없음)
            photo_paths = [c.get("photo_path") for c in cuts if c.get("kind") == "photo"]
            self.assertEqual(len(photo_paths), len(set(photo_paths)))
            self.assertTrue(all(os.path.isfile(p) for p in photo_paths))
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ ⑥ 신비한 건축사전 톤 (라이트 슬레이트)
class ThemeTest(unittest.TestCase):
    def _mean_bright(self, im):
        g = im.convert("L").resize((32, 18))
        v = list(g.getdata())
        return sum(v) / float(len(v) or 1)

    def test_slate_theme_is_light_and_in_palette(self):
        self.assertIn("slate", health_mod.THEMES)
        self.assertEqual(health_mod.theme_of("slate"), "slate")
        top = health_mod.THEMES["slate"]["bg_top"]
        self.assertGreaterEqual(min(top), 235)
        self.assertEqual(health_mod.brand_palette()["themes"], ["dark", "ivory"])
        self.assertEqual(health_mod.brand_palette()["moneycheckTheme"], "slate")

    def test_moneycheck_diagrams_are_light_never_dark_navy(self):
        sl = {"type": "checklist", "title": "2027년 외래진료", "theme": "dark",
              "items": ["연 300회 초과 시 90%", "의원 3만 원 → 27,000원"]}
        for idx in (0, 1, 2):
            im = health_mod.draw_slide(sl, idx=idx, total=3, watermark="머니체크 TV", fmt="moneycheck")
            self.assertGreater(self._mean_bright(im), 190, idx)

    def test_health_format_still_uses_dark_card_on_even_idx(self):
        sl = {"type": "checklist", "title": "건강", "theme": "dark", "items": ["a", "b"]}
        im = health_mod.draw_slide(sl, idx=0, total=2, watermark="알고보면 TV", fmt="health")
        self.assertLess(self._mean_bright(im), 120)


# ------------------------------------------------------------------ ⑦ 설명란·검수보고 건강 모드 잔재 제거
class LeftoverTest(unittest.TestCase):
    def test_moneycheck_notices_have_no_health_disclaimer(self):
        ns = health_mod.notices("머니체크 TV", TOPIC, "squat")
        joined = "\n".join(ns)
        self.assertNotIn("의학적 진단", joined)
        self.assertNotIn("건강·생활 정보", joined)
        self.assertIn("생활 경제", joined)
        # 알고보면 TV 건강 도표는 그대로
        ns2 = health_mod.notices("알고보면 TV", "무릎 운동", "squat")
        self.assertTrue(any("의학적 진단" in x for x in ns2))

    def test_meta_prompt_extra_moneycheck_drops_health_line(self):
        ex = health_mod.meta_prompt_extra(TOPIC, TITLE, "머니체크 TV", "", "squat")
        self.assertNotIn("참고용 건강 정보", ex)
        self.assertIn("생활 경제 정보", ex)

    def test_voice_setting_text_uses_actual_voice(self):
        rep = {"settings": {"voiceEngine": "typecast", "voice": "ko-KR-InJoonNeural"},
               "actualVoiceEngine": "typecast",
               "voiceCombos": [{"engine": "typecast", "model": "ssfm-v30",
                                "voice": "tc_5feb2085cca1a479e73bac37", "count": 40}]}
        self.assertEqual(share_mod._voice_setting_text(rep), "typecast(Yongsik)")
        rep2 = {"settings": {"voiceEngine": "gemini", "geminiVoice": "Charon", "voice": "ko-KR-InJoonNeural"},
                "actualVoiceEngine": "gemini",
                "voiceCombos": [{"engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon",
                                 "count": 30}]}
        self.assertEqual(share_mod._voice_setting_text(rep2), "gemini(Charon)")
        md = share_mod.report_markdown({
            "title": TITLE, "created": "2027-01-02 18:00:00", "modeLabel": share_mod.MONEYCHECK_MODE_LABEL,
            "preset": "squat", "version": "2.3.92", "durationLabel": "9:00", "duration": 540,
            "scenes": 29, "chars": 4300, "charsPerMin": 478,
            "settings": rep2["settings"], "actualVoiceEngine": "gemini",
            "voiceCombos": rep2["voiceCombos"], "subsOn": True, "upload": {"reason": "x"}})
        self.assertIn("성우=gemini(Charon)", md)
        self.assertNotIn("ko-KR-InJoonNeural", md)
        self.assertIn("머니체크 TV", md)
        self.assertNotIn(" · squat", md)

    def test_moneycheck_report_label(self):
        self.assertTrue(share_mod._is_moneycheck_report({}, {"channelName": "머니체크 TV"}))
        self.assertTrue(share_mod._is_moneycheck_report({"hashtags": ["#머니체크TV"]}, {}))
        self.assertFalse(share_mod._is_moneycheck_report({}, {"channelName": "알고보면 TV"}))


# ------------------------------------------------------------------ ⑧ 시각 다양성 게이트 · 버전 계약
class GateAndVersionTest(unittest.TestCase):
    def _photo(self, i):
        return {"cut_no": i, "kind": "photo", "photo": True, "layout": "photo",
                "photo_path": "/p/%d.jpg" % i, "photo_id": "p%d" % i,
                "photo_url": "https://img/%d.jpg" % i}

    def _chart(self, i, layout="checklist"):
        return {"cut_no": i, "kind": "diagram", "photo": False, "layout": layout}

    def test_moneycheck_real_photo_below_45_percent_blocked(self):
        recs = []
        for i in range(1, 41):
            recs.append(self._photo(i) if i % 5 < 2 else self._chart(i))    # 실사 40%
        rep = vm_mod.diversity_report(recs, fmt="moneycheck")
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("실사 비율" in r for r in rep["reasons"]), rep["reasons"])
        recs2 = []
        for i in range(1, 41):
            recs2.append(self._photo(i) if i % 5 < 3 else self._chart(i))   # 실사 60%
        rep2 = vm_mod.diversity_report(recs2, fmt="moneycheck")
        self.assertFalse(any("실사 비율" in r for r in rep2["reasons"]), rep2["reasons"])

    def test_same_layout_run_warns_over_three(self):
        recs = [self._photo(i) for i in range(1, 21)] + [self._chart(i) for i in range(21, 26)]
        rep = vm_mod.diversity_report(recs, fmt="moneycheck")
        self.assertGreaterEqual(rep["maxConsecutiveSameLayout"], 5)
        self.assertTrue(any("같은 레이아웃" in w for w in rep["warnings"]), rep["warnings"])

    def test_version_bumped_and_notes(self):
        # v2.3.93 — 버전이 올라가도 통과하도록 '이상'으로 검사(예전 판도 같은 방식)
        from engine import version as version_mod
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 92))
        notes = _read("version.json")
        self.assertIn('"version": "%s"' % cur, notes)
        self.assertIn("2.3.92", notes)


if __name__ == "__main__":
    unittest.main()
