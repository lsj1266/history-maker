# -*- coding: utf-8 -*-
"""v2.3.56 — 🧹 백지·단색 컷 자동 차단(렌더 전·후) + 대본 딴 주제 혼입 차단 + 포맷 완전 분리.

성재님 2026-12-27 — `zR2Jts0HWko`(r2 · v2.3.54 · Nano Banana 3 28컷) 모바일 캡처:
  · `07/192`·`08/192` 흰 백지 — 사진을 못 구한 photo 컷 폴백이 빈 카드만 그린 버그
  · `04/192` 침대·기상 사진 — `normalize_slide` 가 health ACTION_QUERIES("매일"→healthy morning
    routine senior)를 curiosity 슬라이드에도 덮어씌운 누수
  · 대본에 「지하철 터널·폭우·배수 펌프·상수도관」 혼입 — curiosity 프롬프트의 '다음 편 예고' 예시
  · `"같은사진은 쓰지마"` — 한 편 중복 0 + 이전 편 실사 스톡 ID 재사용 차단

    python -m unittest tests.test_v2356 -v
"""
import hashlib
import importlib.util
import json
import os
import py_compile
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import curiosity as cu            # noqa: E402
from engine import formats as fm               # noqa: E402
from engine import health as hm                # noqa: E402
from engine import quality_guard as qg         # noqa: E402
from engine import used_media as um            # noqa: E402
from engine import updater as updater_mod      # noqa: E402
from engine import version as version_mod      # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
GOOD_TEXT = (
    "매일 타는 아파트 15층 엘리베이터, 만약 케이블이 몽땅 끊어지면 바닥으로 그대로 곤두박질칠까요? "
    "상부 도르래에는 굵기 12mm 특수 강철 와이어 로프가 무려 8가닥이나 팽팽하게 분산 배치되어 있거든요. "
    "그래서 이게 왜 안전하냐면요, 8가닥 중 단 한 가닥만 남아도 전체 무게를 거뜬히 지탱하기 때문입니다."
)
R2_SCRIPT_SCENES = [
    ("매일 타는 아파트 15층 엘리베이터, 케이블이 끊어지면? 상부 도르래에는 12mm 강철 와이어 로프가 8가닥입니다.",
     True),
    ("운행 중에 갑자기 멈추더라도 절대 문을 강제로 열지 마세요. 승강기 틈새로 외부 공기가 계속 통합니다. "
     "그럼 전기가 완전히 끊긴 지하철 터널은 폭우가 쏟아질 때 왜 잠기지 않을까요?", True),
    ("매월 실시하는 정기 안전점검의 승인 마크가 그 증거입니다. "
     "그렇다면 지상 10층 높이의 지하철 터널은 폭우가 쏟아질 때 왜 잠기지 않을까요?", True),
    ("우리가 매일 타고 내리는 일상 속에는 기계 장치의 촘촘한 원리가 숨어 있습니다. "
     "그렇다면 지상 10층 높이의 깊은 지하철 터널은 폭우가 쏟아질 때 왜 물에 잠기지 않을까요? "
     "24시간 쉬지 않고 돌아가는 대형 배수 펌프가 움직이는 지하 수로의 원리가 궁금해집니다.", True),
    ("그렇다면 폭우가 쏟아질 때 지상 아래 깊숙이 파인 지하철 터널은 왜 물에 잠기지 않고 버틸까요? "
     "비가 몰아쳐도 철로가 끄떡없는 이유는 배수 시설 덕분입니다.", False),
    ("24시간 내내 쉴 새 없이 돌아가는 대형 배수 펌프가 지하수를 밖으로 밀어내기 때문인데요. "
     "그렇다면 아스팔트 도로 아래를 지나는 거대한 상수도관은 수십 톤의 수압을 어떻게 견뎌내고 있을까요?", False),
]


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)
    return path


def _white(path, w=1280, h=720):
    from PIL import Image
    Image.new("RGB", (w, h), (255, 255, 255)).save(path, "PNG")
    return path


def _picture(path, w=1280, h=720, seed=0):
    """백지가 아닌 그럴듯한 사진(색 블록) — seed 로 서로 다른 그림을 만든다."""
    from PIL import Image, ImageDraw
    s = int(seed or 0) * 17
    im = Image.new("RGB", (w, h), ((170 + s) % 256, (195 + 2 * s) % 256, (220 + 3 * s) % 256))
    d = ImageDraw.Draw(im)
    for i in range(24):
        x0 = (i * 53 + s) % w
        y0 = (i * 97 + 2 * s) % h
        d.rectangle([x0, y0, x0 + 220, y0 + 150],
                    fill=((i * 37 + s) % 256, (i * 71 + 3 * s) % 256, (i * 113 + 5 * s) % 256))
    im.save(path, "JPEG", quality=92)
    return path


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2356", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


# ---------------------------------------------------------------- ① 버전 · 문서 · 배선
class VersionTest(unittest.TestCase):
    def test_version_is_2356_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 56))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2356(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.56 자세히", readme)
        self.assertIn("quality_guard", readme)
        self.assertIn("FOREIGN_TOPIC_WORDS", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/quality_guard.py", "engine/formats.py", "engine/health.py",
                     "engine/curiosity.py", "engine/script.py", "engine/share.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        srv = _read("서버.py")
        for w in ("quality_guard_mod", "formats_mod", "guard_topic_scenes(scenes, topic_text, plan=plan",
                  "[자동 문지기] 업로드 차단", "video_blank_samples(", "media_dedupe_report(",
                  "fmt=_fmt", "blankFrameCount", "crossEpisodeReuseCount"):
            self.assertTrue(w in srv, w)
        qgd = _read("engine/quality_guard.py")
        for w in ("def blank_report(", "def blank_cuts(", "def video_blank_samples(",
                  "def media_dedupe_report(", "def is_blank_image("):
            self.assertTrue(w in qgd, w)
        shd = _read("engine/share.py")
        for w in ("blankFrameCount", "mediaDuplicateCount", "crossEpisodeReuseCount"):
            self.assertTrue(w in shd, w)


# ---------------------------------------------------------------- ② 백지·단색 판정
class BlankDetectTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2356_blank_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_white_and_black_blank_are_detected(self):
        w = _white(os.path.join(self.td, "w.png"))
        b = os.path.join(self.td, "b.png")
        from PIL import Image
        Image.new("RGB", (1280, 720), (2, 2, 2)).save(b)
        self.assertTrue(qg.blank_report_path(w)["blank"])
        self.assertTrue(qg.blank_report_path(b)["blank"])
        self.assertTrue(qg.is_blank_image(w))

    def test_real_picture_is_not_blank(self):
        p = _picture(os.path.join(self.td, "p.jpg"))
        self.assertFalse(qg.blank_report_path(p)["blank"])

    def test_missing_file_counts_as_blank(self):
        rep = qg.blank_report_path(os.path.join(self.td, "nope.jpg"))
        self.assertTrue(rep["blank"])
        self.assertEqual(rep["reason"], "missing")

    def test_blank_cuts_lists_bad_cut_numbers(self):
        good = _picture(os.path.join(self.td, "g.jpg"))
        bad = _white(os.path.join(self.td, "b.png"))
        recs = [{"path": good, "cut_no": 1}, {"path": bad, "cut_no": 7, "scene": 0,
                                              "text": "와이어 로프가 8가닥"},
                {"path": bad, "cut_no": 8, "scene": 0, "text": "배치되어 있거든요"}]
        rep = qg.blank_cuts(recs)
        self.assertEqual(rep["count"], 2)
        self.assertEqual([c["cut"] for c in rep["cuts"]], [7, 8])

    def test_video_blank_samples_handles_missing_file(self):
        out = qg.video_blank_samples(os.path.join(self.td, "none.mp4"))
        self.assertEqual(out["count"], 0)
        self.assertEqual(out["checked"], 0)


# ---------------------------------------------------------------- ③ 백지 사고 회귀 (r2 재현)
class R2BlankRegressionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2356_r2_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _board_and_stills(self):
        tp = cu.templates(TITLE)
        scenes, narr, sp = [], [], []
        for i in range(4):
            t = GOOD_TEXT if i % 2 == 0 else (
                "상부 도르래에는 12mm 강철 와이어 로프가 8가닥입니다. "
                "조속기가 회전을 감지해 비상정지장치가 1.5m 안에 멈춥니다. "
                "다들 그대로 떨어진다고 생각하기 쉽지만 사실은 구조 덕분에 버팁니다.")
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": t})
            sents, k = [], 0
            for p in re.split(r"(?<=[.?!])\s+", t):
                p = p.strip()
                if not p:
                    continue
                if not p.endswith((".", "?", "!")):
                    p += "."
                sents.append({"text": p, "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
                k += 1
            narr.append({"text": t, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 3.1 + 0.6, 2), "cues": []})
        board = {"preset": "curiosity", "title": TITLE, "slides": [dict(s) for s in
                                                                   (dict(tp[i % len(tp)]) for i in range(4))]}
        for i, sl in enumerate(board["slides"]):
            sl["theme"] = "ivory" if i % 2 == 0 else "dark"
        stills = hm.build_stills(board, 4, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    def test_photo_slide_without_photo_never_renders_blank(self):
        # r2 사고: photo 슬라이드에 사진이 없으면 빈 카드(흰 백지)만 그렸다
        sl = {"type": "photo", "big": "12mm", "title": "상부 도르래 강철 와이어 8가닥", "sub": "",
              "theme": "ivory"}
        out = os.path.join(self.td, "photo_no_photo.png")
        hm.render_still(sl, 6, 192, out, watermark="알고보면 TV")
        self.assertFalse(qg.blank_report_path(out)["blank"],
                         "사진 없는 photo 컷도 글자 카드로 그려져야 한다(백지 금지)")
        # 사진 없는 hook 타입도 글자가 있으니 백지가 아니다
        sl2 = hm._blank_break_slide("상부 도르래에는 12mm 강철 와이어 8가닥입니다", "ivory", "12mm")
        self.assertEqual(sl2["type"], "hook")
        out2 = os.path.join(self.td, "hook_safe.png")
        hm.render_still(sl2, 7, 192, out2)
        self.assertFalse(qg.blank_report_path(out2)["blank"])

    def test_expand_cuts_with_no_stock_results_is_not_blank(self):
        # 사진 검색이 전부 0건이어도(사진 없는 photo 컷) 백지가 나오면 안 된다
        board, scenes, narr, sp, stills = self._board_and_stills()
        old = hm.download_photo
        hm.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            cuts, plan, info = hm.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=lambda q, s, limit=12, page=1: [], videos=False,
                max_seg=5.3, min_seg=3.0, xfade=0.0, should_stop=lambda: False)
        finally:
            hm.download_photo = old
        self.assertGreater(len(cuts), 4)
        bad = [c for c in cuts if qg.blank_report_path(c.get("path")).get("blank")]
        self.assertEqual(bad, [], "사진을 못 구한 컷도 글자 카드로 그려 백지가 없어야 한다")
        self.assertEqual(int(info.get("blankFrameCount") or 0), 0)

    def test_ai_blank_image_is_rejected_and_stock_photo_kept(self):
        board, scenes, narr, sp, stills = self._board_and_stills()
        # 검색은 늘 성공(가짜 후보) → AI 설명 그림이 백지로 오면 불량 처리되어 실사 유지
        def fake_search(q, s, limit=12, page=1):
            toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
            out = []
            for k in range(max(12, int(limit or 12))):
                h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
                tags = " ".join(toks + ["elevator", "cable", "steel"])
                out.append({"id": "cid_" + h, "url": "https://pixabay.test/e_%s.jpg" % h,
                            "title": tags, "tags": tags, "creator": "Pixer",
                            "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pixabay.test/" + h, "width": 1600, "height": 900})
            return out

        class _FakePaidBlank(object):
            def __init__(self):
                self.calls = 0

            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                self.calls += 1
                _white(path)                              # 백지 이미지로 응답
                return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                        "engineKey": "nano3", "seconds": 0.1, "cost": 71, "usd": 0.0504}

        fake = _FakePaidBlank()
        old = hm.download_photo
        hm.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            cuts, plan, info = hm.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=fake_search, videos=False, max_seg=5.3, min_seg=3.0, xfade=0.0,
                settings={"explainImageEngine": "nano3", "paidExplainCount": 8,
                          "paidGeminiKey": "PAIDKEY123456"},
                should_stop=lambda: False, paid_ai_generator=fake)
        finally:
            hm.download_photo = old
        ai = info.get("aiExplain") or {}
        self.assertGreater(int(ai.get("selected") or 0), 0)
        self.assertEqual(int(ai.get("generated") or 0), 0, "백지 AI 그림은 성공으로 세면 안 된다")
        self.assertEqual(int(ai.get("failed") or 0), int(ai.get("selected") or 0))
        self.assertEqual(int(info.get("paidAiCount") or 0), 0)
        self.assertFalse(any(c.get("ai_explain") for c in cuts),
                         "백지 AI 그림은 버리고 주제 맞는 실사를 유지한다")
        bad = [c for c in cuts if qg.blank_report_path(c.get("path")).get("blank")]
        self.assertEqual(bad, [])


# ---------------------------------------------------------------- ④ 대본 딴 주제 가드
class TopicGuardTest(unittest.TestCase):
    def _scenes(self):
        return [{"heading": "장면 %d" % (i + 1), "text": t}
                for i, (t, _ok) in enumerate(R2_SCRIPT_SCENES)]

    def test_foreign_sentences_are_found(self):
        fs = cu.foreign_sentences(self._scenes(), TITLE)
        joined = " ".join(x["text"] for x in fs)
        for w in ("지하철", "폭우", "배수", "상수도관", "수압"):
            self.assertTrue(w in joined, w)
        for x in fs:
            self.assertNotIn("승강기", x["word"], "승강기=엘리베이터 동의어는 딴 주제가 아니다")
            self.assertNotIn("엘리베이터", x["word"])

    def test_guard_removes_foreign_sentences_and_drops_whole_foreign_scenes(self):
        scenes = self._scenes()
        plan = {"scenes": [{"text": s["text"]} for s in scenes],
                "board": {"slides": [{"title": s["heading"]} for s in scenes]}}
        rep = cu.guard_topic_scenes(scenes, TITLE, plan=plan)
        self.assertGreaterEqual(rep["removedSentences"], 5)
        # 3번 장면은 딴 주제 문장을 지우고 남은 문장이 40자 미만 → 장면째 제외
        self.assertEqual(rep["droppedScenes"], [3, 5, 6])
        self.assertEqual(len(scenes), 3)
        self.assertEqual(len(plan["scenes"]), 3)
        self.assertEqual(len(plan["board"]["slides"]), 3)
        all_text = " ".join(s["text"] for s in scenes)
        for w in ("지하철", "폭우", "배수 펌프", "상수도관", "수압"):
            self.assertTrue(w not in all_text, w)
        self.assertTrue(all(len(s["text"]) >= 40 for s in scenes))
        # 원 주제 문장은 남는다
        self.assertIn("승강기 틈새로 외부 공기가 계속 통합니다", scenes[1]["text"])
        self.assertIn("기계 장치의 촘촘한 원리가", scenes[2]["text"])

    def test_prompts_do_not_invite_other_topics(self):
        rules = cu.script_rules(9, topic=TITLE) + cu.plan_prompt("자료", TITLE, 9, 12)
        self.assertNotIn("지하철 터널", rules)
        self.assertNotIn("다음 편의 일상 소재", rules)
        self.assertNotIn("subway tunnel lights", rules)
        self.assertNotIn("water treatment tank", rules)
        self.assertNotIn("다음 편 질문.", rules.split("- 장면 순서")[1].split("\n")[0]
                         if "- 장면 순서" in rules else "")
        self.assertIn("이 영상의 주제는", rules)
        scr = _read("engine/script.py")
        self.assertNotIn("다음 편의 일상 소재", scr)
        self.assertIn("다른 시설·다른 주제를 예고하거나", scr)


# ---------------------------------------------------------------- ⑤ 포맷 완전 분리
class FormatSeparationTest(unittest.TestCase):
    def test_detect_three_formats(self):
        self.assertEqual(fm.detect("health", "curiosity", "", "algobomyeon", "알고보면 TV", TITLE),
                         fm.CURIOSITY)
        self.assertEqual(fm.detect("health", "squat", "money", "moneycheck", "머니체크 TV",
                                   "국민연금 조기수령"), fm.MONEYCHECK)
        self.assertEqual(fm.detect("health", "squat", "", "", "", "아침 기립성 저혈압"), fm.HEALTH)
        self.assertEqual(fm.detect("history", "", "", "", "", "임꺽정"), "")

    def test_curiosity_slide_query_not_overwritten_by_health_action_queries(self):
        # r2 04/192 침대·기상 사진의 원인: "매일" → healthy morning routine senior
        raw = {"type": "hook", "big": "15층 높이",
               "title": "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?",
               "sub": "매일 타는 15층 엘리베이터의 숨은 안전장치",
               "query": "elevator shaft cables", "theme": "ivory"}
        sl = hm.normalize_slide(raw, 0, "아파트 15층 엘리베이터", "curiosity")
        self.assertEqual(sl.get("query"), "elevator shaft cables")
        self.assertNotIn("healthy morning routine senior", json.dumps(sl, ensure_ascii=False))
        # 옛 건강(운동) 프리셋은 기존 그대로 동작(회귀 없음)
        sl_health = hm.normalize_slide(raw, 0, "아파트 15층 엘리베이터", "squat")
        self.assertEqual(sl_health.get("query"), "healthy morning routine senior")

    def test_moneycheck_queries_have_no_health_fallback(self):
        q = hm.queries_for_cut("국민연금 조기수령하면 월 12만 원 손해일까요?",
                               preset="squat", exercise_ok=False, fmt="moneycheck")
        blob = " ".join(q).lower()
        for w in ("senior", "vitamin", "pill", "doctor", "healthy meal", "squat", "workout",
                  "bed", "wake up", "exercise"):
            self.assertTrue(w not in blob, w)
        self.assertTrue(any("pension" in x for x in q), q[:5])
        pre, gen = hm._fallback_photo_queries("squat", False, "moneycheck")
        self.assertEqual(list(pre) + list(gen), list(fm.MONEY_PHOTO_POOL))
        self.assertNotIn("fresh vegetables healthy food", gen)
        self.assertFalse(any(fm.is_health_only_query(x) for x in list(pre) + list(gen)))
        vq = hm.video_queries_for_cut("국민연금 조기수령", preset="squat", exercise_ok=False,
                                      fmt="moneycheck")
        self.assertEqual(vq[:3], fm.money_topic_queries("국민연금 조기수령", limit=3))
        self.assertIn(fm.MONEY_VIDEO_POOL[0], vq)
        self.assertFalse(any(fm.is_health_only_query(x) for x in vq))
        # 옛 건강(health) 은 기존 GENERIC_INFO 풀 그대로
        _p, hgen = hm._fallback_photo_queries("squat", False, "health")
        self.assertIn("fresh vegetables healthy food", hgen)

    def test_curiosity_queries_stay_curiosity(self):
        q = hm.queries_for_cut("상부 도르래에는 12mm 강철 와이어 로프가 8가닥입니다",
                               preset="curiosity", fmt="curiosity")
        self.assertEqual(q[:2], ["steel wire rope", "pulley wheel"])
        blob = " ".join(q).lower()
        for w in ("senior", "vitamin", "bed", "wake up"):
            self.assertTrue(w not in blob, w)


# ---------------------------------------------------------------- ⑥ 중복 · 이전 편 재사용
class MediaDedupeTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2356_dedupe_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_same_episode_duplicate_id_and_hash_are_counted(self):
        a = _picture(os.path.join(self.td, "a.jpg"), seed=1)
        b = _picture(os.path.join(self.td, "b.jpg"), seed=2)
        recs = [{"cut_no": 1, "scene": 0, "asset_id": "111", "photo_url": "https://x/1.jpg",
                 "photo_path": a, "asset_kind": "photo"},
                {"cut_no": 2, "scene": 0, "asset_id": "222", "photo_url": "https://x/2.jpg",
                 "photo_path": b, "asset_kind": "photo"},
                {"cut_no": 3, "scene": 1, "asset_id": "111", "photo_url": "https://x/3.jpg",
                 "photo_path": _picture(os.path.join(self.td, "c.jpg"), seed=3), "asset_kind": "photo"}]
        rep = qg.media_dedupe_report(recs)
        self.assertGreaterEqual(rep["dupCount"], 1)
        self.assertEqual(rep["reuseCount"], 0)

    def test_previous_episode_stock_id_reuse_is_counted(self):
        a = _picture(os.path.join(self.td, "a.jpg"), seed=4)
        recs = [{"cut_no": 1, "scene": 0, "asset_id": "777",
                 "photo_url": "https://pixabay.com/get/777.jpg", "photo_path": a,
                 "asset_kind": "photo"}]
        rep = qg.media_dedupe_report(recs, used_keys={"id:777"})
        self.assertEqual(rep["reuseCount"], 1)
        self.assertEqual(rep["reused"][0]["cut"], 1)
        rep2 = qg.media_dedupe_report(recs, used_keys={"url:https://pixabay.com/get/777.jpg"})
        self.assertEqual(rep2["reuseCount"], 1)

    def test_ai_explain_cuts_are_not_treated_as_stock(self):
        a = _picture(os.path.join(self.td, "a.jpg"), seed=5)
        recs = [{"cut_no": 1, "asset_id": "ai_001", "asset_kind": "ai_explain",
                 "photo_path": a, "ai_explain": True},
                {"cut_no": 2, "asset_id": "ai_001", "asset_kind": "ai_explain",
                 "photo_path": a, "ai_explain": True}]
        rep = qg.media_dedupe_report(recs, used_keys={"id:ai_001"})
        self.assertEqual(rep["dupCount"], 0)
        self.assertEqual(rep["reuseCount"], 0)

    def test_used_media_roundtrip(self):
        path = os.path.join(self.td, "used_media.json")
        n = um.remember([{"id": "555", "url": "https://pixabay.com/get/555.jpg"}],
                        channel="algobomyeon", episode="ep1", path=path)
        self.assertEqual(n, 1)
        ids, urls = um.used_sets(channel="algobomyeon", path=path)
        self.assertIn("555", ids)
        self.assertEqual(um.used_sets(channel="moneycheck", path=path), (set(), set()))


# ---------------------------------------------------------------- ⑦ 서버 품질 게이트
class ServerGateTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2356_gate_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.srv = _load_server()

    class _J(object):
        def __init__(self, mode="health"):
            self.logs = []
            self.base = {"mode": mode}
            self.stats = {}

        def log(self, m):
            self.logs.append(m)

    def test_quality_gate_blocks_blank_cut_and_duplicate_photo(self):
        from engine import video as video_mod
        good = _picture(os.path.join(self.td, "g.jpg"), seed=6)
        bad = _white(os.path.join(self.td, "b.png"))
        job = self._J()
        recs = [{"path": good, "cut_no": 1, "scene": 0, "asset_id": "1",
                 "photo_url": "https://x/1.jpg", "asset_kind": "photo"},
                {"path": bad, "cut_no": 2, "scene": 0, "asset_id": "2",
                 "photo_url": "https://x/2.jpg", "asset_kind": "photo"}]
        old = video_mod.last_render_mode
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            q = self.srv._quality_gate(job, recs, {"engine": "gemini"})
        finally:
            video_mod.last_render_mode = old
        self.assertFalse(q["ok"])
        self.assertEqual(q["blankFrameCount"], 1)
        self.assertEqual(q["blankFrameCuts"][0]["cut"], 2)
        self.assertTrue(any("백지" in m for m in job.logs))
        # 중복 사진(같은 자산 ID) → ok False
        job2 = self._J()
        recs2 = [{"path": good, "cut_no": 1, "scene": 0, "asset_id": "1",
                  "photo_url": "https://x/1.jpg", "asset_kind": "photo"},
                 {"path": _picture(os.path.join(self.td, "g2.jpg"), seed=7), "cut_no": 2, "scene": 0,
                  "asset_id": "1", "photo_url": "https://x/1.jpg", "asset_kind": "photo"}]
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            q2 = self.srv._quality_gate(job2, recs2, {"engine": "gemini"})
        finally:
            video_mod.last_render_mode = old
        self.assertFalse(q2["ok"])
        self.assertGreaterEqual(q2["mediaDuplicateCount"], 1)

    def test_quality_gate_blocks_previous_episode_reuse_and_passes_clean(self):
        from engine import video as video_mod
        a = _picture(os.path.join(self.td, "a.jpg"), seed=8)
        b = _picture(os.path.join(self.td, "b.jpg"), seed=9)
        recs = [{"path": a, "cut_no": 1, "scene": 0, "asset_id": "10",
                 "photo_url": "https://pixabay.com/get/10.jpg", "asset_kind": "photo"},
                {"path": b, "cut_no": 2, "scene": 1, "asset_id": "11",
                 "photo_url": "https://pixabay.com/get/11.jpg", "asset_kind": "photo"}]
        job = self._J()
        job.stats["umUsedKeys"] = {"id:10"}
        old = video_mod.last_render_mode
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            q = self.srv._quality_gate(job, recs, {"engine": "gemini"})
            self.assertFalse(q["ok"])
            self.assertEqual(q["crossEpisodeReuseCount"], 1)
            job2 = self._J()
            job2.stats["umUsedKeys"] = {"id:99"}
            q2 = self.srv._quality_gate(job2, recs, {"engine": "gemini"})
        finally:
            video_mod.last_render_mode = old
        self.assertTrue(q2["ok"], q2.get("warnings"))
        self.assertEqual(q2["blankFrameCount"], 0)
        self.assertEqual(q2["mediaDuplicateCount"], 0)
        self.assertEqual(q2["crossEpisodeReuseCount"], 0)
        self.assertTrue(any("자동 문지기 통과" in m for m in job2.logs))

    def test_server_wiring_for_fmt_and_topic_guard(self):
        src = _read("서버.py")
        self.assertIn("formats_mod.detect(mode, preset, _axis, _ch_id, _ch_name", src)
        self.assertIn("fmt=_fmt", src)
        self.assertIn("curiosity_mod.guard_topic_scenes(scenes, topic_text, plan=plan", src)
        self.assertIn("quality_guard_mod.video_blank_samples(", src)
        self.assertIn("if _blocked:", src)


if __name__ == "__main__":
    unittest.main()
