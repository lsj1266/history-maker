# -*- coding: utf-8 -*-
"""v2.3.34 — 📚 교양·철학 만화 정리(essay) 모드.

성재님 2026-12-23 — 이클립스 「신이 있다면 세상은 왜 이 모양일까 | 신관 12분 정리」를 보고
  "똑같이 만들수있어?" → "만화화면을 만들수있냐고" → "알고보면에 그런기능넣고"

  · 10~12분 비교 정리 대본(7~9챕터 관점 비교) · 영문 다크 만화 일러스트 프롬프트
  · 0원/혼합 비주얼 파이프라인(로컬 일러스트 1순위 → HF 선택 훅 → 무료 명화·판화·실사 + ESSAY_GRADE)
  · 크림화이트·네이비 챕터 타이틀 카드(`01 · 인격신`) · 미니멀 하단 자막 · 9:16 쇼츠 안전 구역(v2.3.33)
  · 별도 서브 채널명 입력 + 전용 토큰(youtube_token_essay.json) · 기존 모드 회귀 없음

    python -m unittest tests.test_v2334 -v
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import essay as essay_mod      # noqa: E402
from engine import story as story_mod      # noqa: E402
from engine import script as script_mod    # noqa: E402
from engine import updater as updater_mod  # noqa: E402
from engine import version as version_mod  # noqa: E402
from engine import video as video_mod      # noqa: E402

_SRV = {}


def _server():
    if "srv" not in _SRV:
        spec = importlib.util.spec_from_file_location("srv_v2334", os.path.join(ROOT, "서버.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SRV["srv"] = mod
    return _SRV["srv"]


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2334_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전·배포
class VersionTest(unittest.TestCase):
    def test_version_is_2334_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 34))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertIn("sha256", v)
        self.assertIn("size", v)


# ---------------------------------------------------------------- ② 모드 등록
class ModeRegistrationTest(unittest.TestCase):
    def test_essay_mode_registered_separately(self):
        self.assertIn("essay", story_mod.MODES)
        self.assertEqual(story_mod.normalize_mode("essay"), "essay")
        self.assertEqual(story_mod.normalize_mode("교양·철학 만화"), "essay")
        self.assertEqual(story_mod.normalize_mode("이클립스"), "essay")
        self.assertTrue(story_mod.is_essay("essay"))
        self.assertFalse(story_mod.is_essay("health"))
        self.assertEqual(story_mod.MODE_TOKEN["essay"], "youtube_token_essay.json")
        self.assertEqual(story_mod.MODE_DIR["essay"], "교양만화")
        self.assertEqual(story_mod.MODE_EMOJI["essay"], "📚")
        self.assertIn("교양·철학 만화", story_mod.MODE_LABEL["essay"])
        self.assertTrue(story_mod.has_presets("essay"))
        self.assertTrue(story_mod.is_text_mode("essay"))
        self.assertTrue(story_mod.is_zero_cost("essay"))
        self.assertTrue(story_mod.normalize_preset("철학", "essay") in essay_mod.PRESETS)
        self.assertTrue(story_mod.preset_list("essay"))

    def test_essay_token_separate_from_health_and_history(self):
        self.assertNotEqual(story_mod.MODE_TOKEN["essay"], story_mod.MODE_TOKEN["health"])
        self.assertNotEqual(story_mod.MODE_TOKEN["essay"], story_mod.MODE_TOKEN["history"])
        self.assertNotIn("essay", story_mod.MODE_TOKEN_FALLBACK)


# ---------------------------------------------------------------- ③ 챕터 구조
class ChapterStructureTest(Base):
    def test_chapter_label(self):
        self.assertEqual(essay_mod.chapter_label(1, "인격신"), "01 · 인격신")
        self.assertEqual(essay_mod.chapter_label(12, "남은 질문"), "12 · 남은 질문")

    def test_fallback_board_has_7_to_9_chapters(self):
        b = essay_mod.fallback_board("신이 있다면 세상은 왜 이 모양일까", "philosophy", 38)
        self.assertTrue(7 <= len(b["chapters"]) <= 9)
        for ch in b["chapters"]:
            self.assertTrue(ch["no"] >= 1)
            self.assertTrue(ch["title"])
            self.assertTrue(ch["promptEn"])
            self.assertTrue(ch["artQueries"])
            self.assertTrue(ch["photoQueries"])
            self.assertEqual(ch["label"], "%02d · %s" % (ch["no"], ch["title"]))
        self.assertEqual(sum(b["beatCounts"]), 38)

    def test_normalize_board_requires_5_chapters(self):
        raw = {"title": "신관 비교", "hook": "1755년 아침이었습니다.",
               "chapters": [{"title": "인격신", "sub": "신은 사람을 빚었는가",
                             "promptEn": "a colossal stone statue of a creator in a ruined cathedral, amber candle glow",
                             "queries": ["baroque painting creation", "gothic cathedral interior"]}
                            for _ in range(6)]}
        b = essay_mod.normalize_board(raw, "신관 비교", 30, "philosophy")
        self.assertIsNotNone(b)
        self.assertEqual(len(b["chapters"]), 6)
        self.assertEqual(b["chapters"][0]["label"], "01 · 인격신")
        self.assertIn("artQueries", b["chapters"][0])
        # 5개 미만이면 받지 않는다(재요청)
        raw2 = dict(raw, chapters=raw["chapters"][:4])
        self.assertIsNone(essay_mod.normalize_board(raw2, "신관 비교", 30, "philosophy"))

    def test_board_to_scenes_and_chapter_markers(self):
        b = essay_mod.fallback_board("1755 리스본 대지진", "lisbon", 32)
        scenes = essay_mod.board_to_scenes(b, "1755 리스본 대지진", 32)
        self.assertEqual(len(scenes), 32)
        self.assertEqual(scenes[0]["chapter_no"], 1)
        self.assertEqual(scenes[0]["beat"], 1)
        # 챕터마다 첫 비트가 1이고, 장면 heading 이 챕터 제목과 같다
        for ch in b["chapters"]:
            beats = [s for s in scenes if s["chapter_no"] == ch["no"]]
            self.assertTrue(beats)
            self.assertEqual(beats[0]["beat"], 1)
            self.assertEqual(beats[0]["heading"], ch["title"])
            self.assertEqual(beats[0]["chapter_label"], ch["label"])
        plan = [{"duration": 20.0} for _ in scenes]
        marks = essay_mod.chapter_markers(plan, scenes)
        self.assertEqual(len(marks), len(b["chapters"]))
        self.assertEqual(marks[0]["t"], 0)
        self.assertTrue(marks[0]["label"].startswith("01 · "))
        self.assertEqual(marks[0]["label"], "01 · " + b["chapters"][0]["title"])
        self.assertTrue(all(marks[i]["t"] < marks[i + 1]["t"] for i in range(len(marks) - 1)))

    def test_script_rules_and_plan_prompt(self):
        rules = story_mod.script_rules("essay", "philosophy")
        self.assertIn("7~9", rules)
        self.assertIn("1755", rules)
        self.assertIn("비교", rules)
        prompt = essay_mod.plan_prompt("자료 본문", "신이 있다면 세상은 왜 이 모양일까", 15, 38,
                                       preset="philosophy")
        for token in ("chapters", "promptEn", "queries", "7~9", "15", "38"):
            self.assertIn(token, prompt)
        self.assertIn("신이 있다면 세상은 왜 이 모양일까", prompt)

    def test_script_plan_prompt_dispatches_essay(self):
        p = script_mod._plan_prompt("자료", "신관", 15, 38, "", "", "essay", "philosophy")
        self.assertIn("chapters", p)
        self.assertIn("promptEn", p)


# ---------------------------------------------------------------- ④ 만화·일러스트 프롬프트 (밝은 2D 웹툰·애니 선화)
class VisualPromptTest(Base):
    def test_visual_prompt_bright_clean_webtoon_style(self):
        ch = essay_mod.fallback_board("x", "philosophy", 0)["chapters"][3]
        p = essay_mod.visual_prompt(ch)
        self.assertTrue(p.startswith("16:9 bright clean 2D webtoon anime style illustration"))
        self.assertIn("crisp ink outlines", p)
        self.assertIn("flat cel shading", p)
        self.assertIn("no text", p)
        self.assertIn("no speech bubbles", p)
        self.assertIn("no watermark", p)
        self.assertNotIn("dark moody", p)
        self.assertIn("no dark horror mood", p)
        self.assertLessEqual(len(p), 700)
        # 장면마다 다른 구도(샷)를 돌려 쓴다
        self.assertNotEqual(essay_mod.visual_prompt(ch, 0), essay_mod.visual_prompt(ch, 1))

    def test_korean_prompt_falls_back_to_english_template(self):
        ch = essay_mod.normalize_chapter({"title": "악의 문제", "promptEn": "한국어 설명만 있음"}, 4, "x", "philosophy")
        self.assertRegex(ch["promptEn"], r"[A-Za-z]")
        p = essay_mod.visual_prompt(ch)
        self.assertIn("no speech bubbles", p)
        self.assertIn("bright clean 2D webtoon", p)


# ---------------------------------------------------------------- ⑤ ESSAY_GRADE 필터 (밝고 따뜻한 웹툰 톤)
class EssayGradeTest(Base):
    def test_filter_string_is_bright_and_warm_not_dark(self):
        g = video_mod.ESSAY_GRADE
        self.assertEqual(essay_mod.ESSAY_GRADE, g)
        for token in ("contrast=1.03", "brightness=0.05", "saturation=1.12", "colorbalance=", "unsharp="):
            self.assertIn(token, g)
        self.assertNotIn("brightness=-", g, "어둡게 누르지 않는다")
        self.assertNotIn("vignette=", g, "어두운 비네트 없음")
        # 따뜻한 워밍(하이라이트 빨강↑·파랑↓)
        self.assertIn("rh=0.03", g)
        self.assertIn("bh=-0.03", g)

    def test_apply_essay_grade_brightens_and_warms(self):
        from PIL import Image, ImageStat
        img = Image.new("RGB", (320, 180), (200, 200, 200))
        out = essay_mod.apply_essay_grade(img)
        self.assertEqual(out.size, (320, 180))
        l_in = ImageStat.Stat(img.convert("L")).mean[0]
        l_out = ImageStat.Stat(out.convert("L")).mean[0]
        self.assertGreater(l_out, l_in, "밝고 보기 편하게 밝아진다")
        self.assertGreaterEqual(l_out, 205.0, "과하게 어둡지 않다")
        # 회색판은 크림·따뜻한 쪽(빨강 ≥ 파랑)으로 기운다
        r, g, b = ImageStat.Stat(out).mean
        self.assertGreater(r, b)
        # 선명하게: 색이 있는 그림의 채도가 올라간다
        colorful = Image.new("RGB", (320, 180), (210, 110, 50))
        sat_in = ImageStat.Stat(colorful.convert("HSV")).mean[1]
        sat_out = ImageStat.Stat(essay_mod.apply_essay_grade(colorful).convert("HSV")).mean[1]
        self.assertGreater(sat_out, sat_in)

    def test_grade_file_saves_jpeg(self):
        from PIL import Image
        src = os.path.join(self.td, "src.png")
        dst = os.path.join(self.td, "dst.jpg")
        Image.new("RGB", (640, 360), (180, 140, 90)).save(src)
        essay_mod.grade_file(src, dst)
        self.assertTrue(os.path.isfile(dst))
        self.assertEqual(Image.open(dst).size, (640, 360))


# ---------------------------------------------------------------- ⑥ 로컬 일러스트 우선 매핑
class LocalIllustrationTest(Base):
    def _chapters(self):
        return essay_mod.fallback_board("x", "philosophy", 0)["chapters"]

    def test_map_priority_number_keyword_then_order(self):
        from PIL import Image
        d = os.path.join(self.td, "ill")
        os.makedirs(d)
        for fn in ("01_hook.png", "ch02_인격신.png", "기계_시계.png", "zzz_last.png"):
            Image.new("RGB", (800, 450), (90, 90, 90)).save(os.path.join(d, fn))
        with open(os.path.join(d, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("not an image")
        m = essay_mod.map_local_illustrations(self._chapters()[:4], d)
        self.assertEqual(os.path.basename(m[1]), "01_hook.png", "① 번호 접두어 우선")
        self.assertEqual(os.path.basename(m[2]), "ch02_인격신.png")
        self.assertEqual(os.path.basename(m[3]), "기계_시계.png", "② 제목 낱말 매칭(기계)")
        self.assertEqual(os.path.basename(m[4]), "zzz_last.png", "③ 남은 파일 순서 매핑")
        self.assertNotIn("notes.txt", [os.path.basename(v) for v in m.values()])

    def test_build_stills_local_first_grade_fallback_and_credits(self):
        from PIL import Image, ImageStat
        d = os.path.join(self.td, "ill")
        os.makedirs(d)
        Image.new("RGB", (1600, 900), (40, 120, 200)).save(os.path.join(d, "01_question.png"))
        Image.new("RGB", (1600, 900), (200, 150, 40)).save(os.path.join(d, "ch02_인격신.png"))
        b = essay_mod.fallback_board("신관 비교", "philosophy", 16)
        scenes = essay_mod.board_to_scenes(b, "신관 비교", 16)
        folder = os.path.join(self.td, "job")
        os.makedirs(folder)
        calls = {"art": 0, "stock": 0}

        def art(q, s):
            calls["art"] += 1
            return [{"url": "https://commons.test/a%d.jpg" % calls["art"], "title": "painting " + q,
                     "tags": q, "width": 1280, "height": 720, "source": "wikimedia",
                     "license": "Public domain", "creator": "Old Master", "page": "https://commons.test/p"}]

        def stock(q, s):
            calls["stock"] += 1
            return [{"url": "https://pix.test/p%d.jpg" % calls["stock"], "title": "photo " + q,
                     "tags": q, "width": 1280, "height": 720, "source": "pixabay",
                     "license": "Pixabay License", "creator": "photog", "page": "https://pix.test/x"}]

        def dl(u, dest):
            Image.new("RGB", (1280, 720), (170, 170, 170)).save(dest, "JPEG", quality=92)
            return dest

        out = essay_mod.build_stills(b, scenes, folder, log=lambda *a: None, settings={},
                                     art_searcher=art, stock_searcher=stock, downloader=dl, local_dir=d)
        self.assertEqual(len(out), 16)
        # 챕터 첫 비트(1·2번 챕터)는 로컬 일러스트 1순위
        self.assertEqual(out[0]["source"], "essay_local")
        self.assertEqual(os.path.basename(out[0]["credit"]).split(": ")[-1], "01_question.png")
        ch2_first = next(i for i, s in enumerate(scenes) if s["chapter_no"] == 2 and s["beat"] == 1)
        self.assertEqual(out[ch2_first]["source"], "essay_local")
        # 나머지 보조 컷은 무료 명화·판화/실사 + ESSAY_GRADE 그레이딩
        non_local = [r for r in out if r["source"] != "essay_local"]
        self.assertTrue(non_local)
        self.assertTrue(all(r["source"] in ("essay_art", "essay_stock", "essay_card") for r in non_local))
        self.assertTrue(any(r["source"] == "essay_art" for r in non_local))
        # 그레이딩 결과(회색 170 → 더 밝고 따뜻한 웹툰 톤)
        im = Image.open(non_local[0]["path"]).convert("RGB")
        self.assertGreater(ImageStat.Stat(im.convert("L")).mean[0], 172.0)
        r, g, bl = ImageStat.Stat(im).mean
        self.assertGreater(r, bl)
        # 출처 크레딧이 남는다
        self.assertTrue(essay_mod.photo_credits(b))
        self.assertTrue(any("Wikimedia" in c or "Pixabay" in c for c in essay_mod.photo_credits(b)))

    def test_hf_hook_optional_safe_fallback(self):
        # 토큰 없으면 생성 시도 없이 None
        self.assertIsNone(essay_mod.hf_generate("16:9 dark illustration", os.path.join(self.td, "x.png"),
                                                settings={}))
        # generator 스텁이 이미지를 주면 핵심 챕터 컷이 essay_hf
        from PIL import Image
        b = essay_mod.fallback_board("x", "philosophy", 8)
        scenes = essay_mod.board_to_scenes(b, "x", 8)
        folder = os.path.join(self.td, "job2")
        os.makedirs(folder)

        def gen(prompt, out_path):
            Image.new("RGB", (1280, 720), (60, 60, 80)).save(out_path, "PNG")
            return out_path

        def none_search(q, s):
            return []

        out = essay_mod.build_stills(b, scenes, folder, log=lambda *a: None, settings={},
                                     art_searcher=none_search, stock_searcher=none_search,
                                     generator=gen)
        self.assertEqual(out[0]["source"], "essay_hf")
        # 검색이 0건이고 핵심 컷이 있으면 재사용, 핵심 컷이 없는 챕터는 다크 카드 폴백(멈추지 않음)
        self.assertTrue(all(r["path"] and os.path.isfile(r["path"]) for r in out))

    def test_build_stills_never_fails_without_any_source(self):
        b = essay_mod.fallback_board("x", "philosophy", 8)
        scenes = essay_mod.board_to_scenes(b, "x", 8)
        folder = os.path.join(self.td, "job3")
        os.makedirs(folder)
        out = essay_mod.build_stills(b, scenes, folder, log=lambda *a: None, settings={},
                                     art_searcher=lambda q, s: [], stock_searcher=lambda q, s: [])
        self.assertEqual(len(out), 8)
        self.assertTrue(all(r["source"] == "essay_card" for r in out))
        self.assertTrue(all(os.path.isfile(r["path"]) for r in out))


# ---------------------------------------------------------------- ⑦ 챕터 타이틀 카드 · 자막
class TitleCardTest(Base):
    def test_chapter_card_cream_navy_bar_gold_number_label(self):
        from PIL import Image
        p = os.path.join(self.td, "card.png")
        info = essay_mod.render_chapter_card(1, "인격신", "신은 사람을 빚어 만들었는가", path=p,
                                             watermark="알고보면 TV")
        self.assertEqual(info["label"], "01 · 인격신")
        im = Image.open(p).convert("RGB")
        self.assertEqual(im.size, (1920, 1080))
        x0, y0, x1, y1 = info["box"]
        self.assertTrue(0 < x0 < x1 < 1920 and 0 < y0 < y1 < 1080)
        # 크림화이트 반투명 바(밝고 깔끔)
        bar = im.getpixel((x0 + 6, (y0 + y1) // 2))
        self.assertGreater(min(bar), 200, "크림화이트 바")
        # 네이비 테두리·글씨 · 골드 번호 픽셀이 실제로 있다
        px = list(im.crop((x0, y0, x1, y1)).getdata())
        navy = sum(1 for r, g, b in px if r < 100 and b >= r)
        gold = sum(1 for r, g, b in px if r > 190 and 120 < g < 200 and b < 130)
        self.assertGreater(navy, 200)
        self.assertGreater(gold, 200)

    def test_chapter_card_overlay_small_png_and_position(self):
        from PIL import Image
        p = os.path.join(self.td, "card_ov.png")
        info = essay_mod.render_chapter_card_overlay(4, "대지진 1755", "1755년 11월 1일", path=p)
        im = Image.open(p).convert("RGBA")
        self.assertEqual(im.size, (info["w"], info["h"]))
        self.assertEqual(im.getpixel((0, 0))[3], 0, "카드 바깥은 투명")
        self.assertEqual((info["x"], info["y"]), ((1920 - info["w"]) // 2, (1080 - info["h"]) // 2))

    def test_minimal_subtitle_cream_navy_bottom(self):
        from PIL import Image
        p = os.path.join(self.td, "sub.png")
        path, box = essay_mod.render_subtitle_png("1755년 11월 1일 아침, 리스본의 성당들은 사람들로 가득했습니다.",
                                                 p)
        self.assertTrue(os.path.isfile(path))
        self.assertGreaterEqual(box["y"], int(1080 * 0.8), "미니멀 자막은 화면 아래쪽")
        self.assertLessEqual(box["y"] + box["h"], 1080)
        im = Image.open(p).convert("RGBA")
        px = list(im.getdata())
        self.assertTrue(any(a > 200 and r > 230 and g > 225 and b > 210 for r, g, b, a in px), "크림화이트 바")
        self.assertTrue(any(a > 200 and r < 100 and b >= r for r, g, b, a in px), "네이비 글씨·포인트")

    def test_render_scene_overlays_chapter_cards_and_subtitles(self):
        b = essay_mod.fallback_board("x", "philosophy", 8)
        scenes = essay_mod.board_to_scenes(b, "x", 8)   # 챕터 8개 × 1비트
        plan = [{"duration": 15.0, "image": "", "cues": []} for _ in scenes]
        nar = [{"text": "문장입니다.", "duration": 14.0,
                "sentences": [{"start": 0, "end": 7, "text": "첫 번째 문장입니다."},
                              {"start": 7, "end": 14, "text": "두 번째 문장입니다."}]} for _ in scenes]
        out_dir = os.path.join(self.td, "ov")
        ov = essay_mod.render_scene_overlays(scenes, nar, plan, out_dir, subs_on=True,
                                             log=lambda *a: None)
        self.assertEqual(len(ov), 8)
        for i in range(8):
            rows = ov[i]
            cards = [r for r in rows if r.get("start") == 0.0 and r.get("fade")]
            self.assertEqual(len(cards), 1, "챕터 시작 장면에 타이틀 카드")
            self.assertTrue(os.path.isfile(cards[0]["png"]))
            self.assertIsNotNone(cards[0].get("x"))
            self.assertIsNotNone(cards[0].get("y"))
            subs = [r for r in rows if r.get("png") and not r.get("fade")]
            self.assertEqual(len(subs), 2)
            self.assertTrue(all(os.path.isfile(r["png"]) for r in subs))


# ---------------------------------------------------------------- ⑧ 9:16 쇼츠 안전 구역
class ShortsSafeZoneTest(Base):
    def _frame(self, title="신이 있다면 세상은\n왜 이 모양일까", subtitle="1755년 리스본 대지진이 신관을 바꿔 놓았습니다.",
               name="f.png"):
        p = os.path.join(self.td, name)
        return essay_mod.make_essay_frame(p, title=title, subtitle=subtitle, badge="알고보면 TV"), p

    def test_safe_zone_same_as_v2333(self):
        from PIL import Image
        info, p = self._frame()
        im = Image.open(p).convert("RGBA")
        self.assertEqual(im.size, (720, 1280))
        self.assertTrue(info.get("full"))
        self.assertEqual(tuple(info.get("media")), (0, 0, 720, 1280))
        bx0, by0, bx1, by1 = info["badge"]
        self.assertGreaterEqual(by0, 120, "배지는 ← 화살표 아래 y>=120px")
        self.assertGreater(im.getpixel((bx0 + 20, (by0 + by1) // 2))[3], 200)
        self.assertTrue(info["titleBoxes"])
        top = min(b[1] for b in info["titleBoxes"])
        bottom = max(b[3] for b in info["titleBoxes"])
        self.assertGreaterEqual(top, int(1280 * 0.14))
        self.assertLessEqual(bottom, int(1280 * 0.24) + 1)
        for b in info["titleBoxes"]:
            self.assertGreaterEqual(b[0], int(round(720 * 0.08)))
            self.assertLessEqual(b[2], int(round(720 * 0.84)) + 1)
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertLessEqual(sy1, 870)
        self.assertLessEqual(sy1, int(1280 * 0.675) + 1)
        self.assertLessEqual(sx1, 610)
        self.assertGreaterEqual(sx0, 57)
        # v2.3.77 — 유튜브 쇼츠 하단 UI(화면 위 65%부터) 위로 자막을 올렸다
        self.assertLessEqual(sy1, int(1280 * 0.62) + 1)
        self.assertGreater(sy0, int(1280 * 0.40))
        self.assertGreater(im.getpixel(((sx0 + sx1) // 2, (sy0 + sy1) // 2))[3], 200)
        for x, y in ((10, 10), (700, 1100), (660, 820), (360, 1180), (360, 1000)):
            self.assertEqual(im.getpixel((x, y))[3], 0, "안전 구역 밖 %s,%s 는 비어야 한다" % (x, y))
        # 크림화이트 칩 + 네이비 테두리·글씨 + 골드 액센트
        px = list(im.getdata())
        self.assertTrue(any(a > 200 and r > 230 and g > 225 and b > 210 for r, g, b, a in px))
        self.assertTrue(any(a > 180 and r < 100 and b >= r for r, g, b, a in px))
        self.assertTrue(any(a > 180 and r > 190 and 120 < g < 200 and b < 130 for r, g, b, a in px))

    def test_long_subtitle_two_lines_stays_in_safe_zone(self):
        from PIL import Image
        long_sub = ("허벅지 근육이 계속 빠지는 이유는 아침에 벌떡 일어나기 때문입니다. "
                    "오늘부터 3분만 따라 해 보세요. 그리고 1755년 리스본 대지진처럼 갑자기 찾아옵니다.")
        info, p = self._frame(title="1755년 리스본 대지진 — 신은 어디 있었나 정말로 궁금합니다",
                              subtitle=long_sub, name="f_long.png")
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertLessEqual(sy1, 870)
        self.assertLessEqual(sx1, 610)
        self.assertGreaterEqual(sx0, 57)
        self.assertLessEqual(sy0, sy1)
        im = Image.open(p).convert("RGBA")
        band = im.crop((0, 880, 720, 1280))
        self.assertEqual(sum(px[3] for px in band.getdata()), 0)

    def test_server_essay_shorts_use_safe_frame(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("essay_mod.make_essay_frame(", src)
        self.assertIn("elif essay_on:", src)


# ---------------------------------------------------------------- ⑨ UI · 서버 연결 계약
class ServerUiContractTest(unittest.TestCase):
    def test_server_essay_pipeline_hooks(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for token in ("essay_mod.build_stills(", "essay_mod.chapter_markers(",
                      "essay_mod.render_scene_overlays(", "video_mod.ESSAY_GRADE if essay_on",
                      "essay_mod.board_summary(", "def _essay_budget(", "def _essay_channel_name(",
                      'if "essayChannelName" in b:', 'if "essayIllustDir" in b:',
                      "essayChannelName", "essayPhotoCredits", "essayOverlays"):
            self.assertIn(token, src, token)
        # 기존 health 연결은 그대로 남아 있다
        for token in ("shorts_mod.make_health_frame(", "first_boost=bool(health_on)",
                      "video_mod.HEALTH_GRADE", "health_mod.build_stills("):
            self.assertIn(token, src, token)

    def test_server_minutes_budget_channel_name(self):
        srv = _server()
        self.assertEqual(srv._norm_minutes(30, "essay"), 15)
        self.assertEqual(srv._norm_minutes(15, "essay"), 15)
        self.assertEqual(srv._norm_minutes(5, "essay"), 5)
        n, per = srv._essay_budget(15)
        self.assertEqual(n, 38)
        self.assertTrue(25 <= per <= 200)
        self.assertEqual(srv._essay_channel_name({}), "알고보면 TV")
        self.assertEqual(srv._essay_channel_name({"essayChannelName": "알고보면 교양"}), "알고보면 교양")
        st = srv.state_payload()
        self.assertIn("essayChannelName", st)
        self.assertIn("essayIllustDir", st)
        keys = [m["key"] for m in st["modes"]]
        self.assertIn("essay", keys)
        self.assertEqual([m["tokenFile"] for m in st["modes"] if m["key"] == "essay"],
                         ["youtube_token_essay.json"])
        self.assertEqual(len(st["modePresets"]["essay"]), len(essay_mod.PRESETS))

    def test_index_html_has_essay_mode_and_subchannel_input(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for token in ('data-v="essay"', "📚 교양·철학 만화 정리", "function isEssay()",
                      'id="essayChannelName"', 'id="essayIllustDir"',
                      "saveEssayChannelName()", "saveEssayIllustDir()"):
            self.assertIn(token, html, token)
        # 기존 모드 버튼은 그대로
        for token in ('data-v="health"', 'data-v="history"', 'data-v="infographic"'):
            self.assertIn(token, html, token)


# ---------------------------------------------------------------- ⑩ 기존 모드 회귀
class ExistingModesRegressionTest(unittest.TestCase):
    def test_health_mode_unchanged(self):
        from engine import health as health_mod
        self.assertEqual(story_mod.normalize_mode("health"), "health")
        self.assertTrue(story_mod.is_health("health"))
        self.assertTrue(story_mod.is_zero_cost("health"))
        self.assertTrue(story_mod.is_text_mode("health"))
        self.assertEqual(story_mod.MODE_TOKEN["health"], "youtube_token_health.json")
        self.assertEqual(story_mod.MODE_DIR["health"], "건강창고")
        self.assertEqual(story_mod.script_rules("health", "squat"), health_mod.script_rules("squat"))
        self.assertIn("알고보면 TV", story_mod.MODE_LABEL["health"])
        self.assertFalse(story_mod.is_essay("health"))
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")

    def test_history_mode_unchanged(self):
        self.assertEqual(story_mod.normalize_mode("history"), "history")
        self.assertFalse(story_mod.is_essay("history"))
        self.assertFalse(story_mod.is_zero_cost("history"))
        self.assertFalse(story_mod.is_text_mode("history"))
        self.assertFalse(story_mod.has_presets("history"))
        self.assertEqual(story_mod.normalize_preset("issue", "history"), "")
        self.assertEqual(story_mod.MODE_DIR["history"], "")
        self.assertEqual(story_mod.MODE_TOKEN["history"], "youtube_token_history.json")

    def test_existing_story_stickman_sleep_chart_infographic_untouched(self):
        self.assertTrue(story_mod.is_story("story"))
        self.assertTrue(story_mod.is_stickman("stickman"))
        self.assertTrue(story_mod.is_sleep("sleep"))
        self.assertTrue(story_mod.is_chart("chart"))
        self.assertTrue(story_mod.is_infographic("infographic"))
        self.assertEqual(story_mod.script_rules("story", "issue"), story_mod.script_rules("story", "issue"))
        self.assertNotIn("7~9", story_mod.script_rules("story", "issue"))
        self.assertNotIn("has_presets", story_mod.script_rules("story", "issue"))

    def test_updater_parse_version(self):
        self.assertEqual(updater_mod.parse_version("2.3.34"), (2, 3, 34))
        self.assertGreater(updater_mod.parse_version("2.3.34"), updater_mod.parse_version("2.3.33"))


if __name__ == "__main__":
    unittest.main()
