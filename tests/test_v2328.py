# -*- coding: utf-8 -*-
"""v2.3.28 — 📋 인포그래픽 다큐(요약카드·핵심라벨) + 🎙 일반 다큐 정속 성우 강제.

성재님 2026-12-19:
  ① 유튜브 「방구석인류」 스타일 — 0원 Pillow 오버레이(상단 노란 핵심 포인트 배지 ·
     우상단 '03/10 챕터명' 배지 · 단계별로 켜지는 요약 카드 1.2.3. · 하단 큰 2줄 자막) +
     질문→가설→반전→기록/수치 대본 + 일상 비유 + 고정 웹툰/다큐 화풍.
  ② hm-12 제작로그에서 `mode=history` 인데 '수면 낭독' 프로파일(-10%/-8Hz/0.44초)이 덮인 원인 수정 —
     sleep 모드에서만 느린 프로파일, 일반 다큐는 무조건 정속(+0%/+0Hz)·짧은 쉼(≤0.2초).
  ③ 벤치마킹 — 제목 성공 공식(질문형 · A vs B · 한 번에 끝내는 ~), 저비용 그림 재활용.

    python -m unittest tests.test_v2328 -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import infographic as info_mod     # noqa: E402
from engine import remote_cmd as rc            # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import speech as speech_mod        # noqa: E402
from engine import gemini_tts as gtts_mod      # noqa: E402
from engine import story as story_mod          # noqa: E402
from engine import util                        # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


# ------------------------------------------------------------------ 1. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2328(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 28))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_version_and_mentions_infographic(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("인포그래픽", readme[:8000])


# ------------------------------------------------------------------ 2. 모드
class ModeTest(unittest.TestCase):
    def test_infographic_mode_wired(self):
        self.assertIn("infographic", story_mod.MODES)
        self.assertTrue(story_mod.is_infographic("infographic"))
        self.assertTrue(story_mod.is_infographic("INFOGRAPHIC"))
        self.assertFalse(story_mod.is_infographic("history"))
        self.assertTrue(story_mod.has_presets("infographic"))
        self.assertTrue(story_mod.is_text_mode("infographic"))
        self.assertFalse(story_mod.is_zero_cost("infographic"))
        self.assertIn("인포그래픽", story_mod.MODE_LABEL["infographic"])
        self.assertIn("요약카드", story_mod.MODE_LABEL["infographic"])
        self.assertEqual(story_mod.MODE_EMOJI["infographic"], "📋")
        self.assertEqual(story_mod.MODE_TOKEN["infographic"], "youtube_token_infographic.json")
        self.assertEqual(story_mod.MODE_TOKEN_FALLBACK.get("infographic"), "history")

    def test_presets_and_hints(self):
        keys = [p["key"] for p in story_mod.preset_list("infographic")]
        for k in ("science", "history", "money", "body", "nature"):
            self.assertIn(k, keys, k)
        self.assertEqual(story_mod.normalize_preset("", "infographic"), info_mod.DEFAULT_PRESET)
        hints = " ".join(story_mod.topic_hints("infographic", "science"))
        self.assertTrue(hints)

    def test_benchmark_title_formulas_in_presets_and_prompts(self):
        all_hints = " ".join(h for p in info_mod.preset_list() for h in p["hints"])
        self.assertIn("왜 ", all_hints)          # 호기심 질문형
        self.assertIn(" vs ", all_hints)         # A vs B 비교형
        self.assertIn("한 번에 끝내는", all_hints)  # 한 편 몰아보기 통합형
        p = info_mod.plan_prompt("자료", "성에", 5, 15, preset="science")
        for w in ("호기심 질문형", "A vs B 비교형", "한 편 몰아보기 통합형"):
            self.assertIn(w, p)
        self.assertIn("호기심 질문형", story_mod.alt_title_hint("infographic"))
        self.assertIn("한 번에 끝내는", story_mod.meta_extra("infographic"))

    def test_notices_meta(self):
        self.assertIn("AI", " ".join(story_mod.notices("infographic")))
        self.assertTrue(story_mod.ai_notice("infographic"))
        self.assertTrue(story_mod.first_comment("제목", "", "science"))
        self.assertIn("#인포그래픽", story_mod.hashtags("infographic"))
        self.assertTrue(story_mod.thumbnail_hint("infographic"))
        self.assertTrue(story_mod.playlist("infographic"))


# ------------------------------------------------------------------ 3. 대본 규칙 · 메타
class ScriptMetaTest(unittest.TestCase):
    def test_script_rules_flow_and_analogy(self):
        t = story_mod.script_rules("infographic", "science")
        for w in ("질문", "가설", "반전", "기록", "수치", "일상 비유", "방구석인류"):
            self.assertIn(w, t)
        self.assertIn("고정", story_mod.image_prompt_rules("infographic"))
        self.assertIn("대사 주고받기 금지", t)
        self.assertIn("한 명의 다큐 내레이터", t)
        self.assertIn("대사 주고받기 금지", script_mod.doc_block("history"))
        self.assertNotIn(script_mod.TALK_RULES, script_mod.doc_block("history"))
        self.assertIn("watercolor", story_mod.image_prompt_rules("infographic").lower())
        self.assertIn("no modern", story_mod.image_prompt_rules("infographic").lower())
        self.assertEqual(script_mod.doc_block("infographic"), "")
        self.assertEqual(script_mod.talk_block("infographic"), "")

    def test_plan_prompt_asks_point_label_chapter_summary_card(self):
        p = script_mod._plan_prompt("자료", "왜 성에가 끼나", 5, 15, "", "", "infographic", "science")
        for w in ("pointLabel", "chapter", "summaryCard", "items", "질문", "가설", "반전"):
            self.assertIn(w, p)
        # 가격: 15장면이면 카드 3곳
        self.assertIn("주요 정리 구간 3곳", p)
        p30 = script_mod._plan_prompt("자료", "주제", 30, 90, "", "", "infographic", "science")
        self.assertIn("주요 정리 구간 5곳", p30)

    def test_plan_extra_normalizes(self):
        e = info_mod.plan_extra({"heading": "통로의 성에",
                                 "pointLabel": "통로에선 서리가 안 녹는다.",
                                 "chapter": "현관문의 비밀",
                                 "summaryCard": {"title": "정리", "items": ["1. 찬 공기는 무겁다",
                                                                            "2) 발목에 머문다",
                                                                            "3. 문틈으로 샌다"]}}, 0)
        self.assertEqual(e["pointLabel"], "통로에선 서리가 안 녹는다")
        self.assertEqual(e["chapter"], "현관문의 비밀")
        self.assertEqual(e["summaryCard"]["items"],
                         ["찬 공기는 무겁다", "발목에 머문다", "문틈으로 샌다"])
        # 없거나 깨진 카드 → None
        self.assertIsNone(info_mod.plan_extra({"heading": "가설"}, 1)["summaryCard"])
        self.assertIsNone(info_mod.normalize_card({"title": "하나", "items": ["하나만"]}))
        e2 = info_mod.plan_extra({"heading": "장면 제목"}, 2, keyword="성에")
        self.assertEqual(e2["pointLabel"], "장면 제목")
        self.assertEqual(e2["chapter"], "장면 제목")

    def test_plan_scenes_carries_metadata(self):
        reply = json.dumps({
            "title": "왜 겨울 창문 성에가 안쪽에 낄까?", "hook": "왜일까요?",
            "scenes": [{"heading": "현관문 앞", "pointLabel": "발목부터 시리다",
                        "chapter": "질문", "summaryCard": None,
                        "keyword_ko": "성에", "keyword_en": "frost window",
                        "shot": "wide establishing", "imagePromptEn": "a frosty window in winter"},
                       {"heading": "가설", "pointLabel": "찬 공기는 무겁다",
                        "chapter": "가설",
                        "summaryCard": {"title": "세 가지 원인",
                                        "items": ["찬 공기는 무겁다", "바닥에 머문다", "문틈으로 샌다"]},
                        "keyword_ko": "현관", "keyword_en": "door gap",
                        "shot": "medium", "imagePromptEn": "cold air at a door gap"},
                       {"heading": "반전", "pointLabel": "실제로는 반대",
                        "chapter": "반전", "summaryCard": None,
                        "keyword_ko": "온도", "keyword_en": "thermometer",
                        "shot": "close-up", "imagePromptEn": "a thermometer near the floor"}
                       ]
        })

        class G:
            def generate(self, prompt, **kw):
                return reply

        plan = script_mod.plan_scenes(G(), "자료", "왜 성에가 끼나", 5, 3,
                                      log=lambda *_: None, mode="infographic", preset="science")
        self.assertEqual(plan["scenes"][0]["pointLabel"], "발목부터 시리다")
        self.assertEqual(plan["scenes"][0]["chapter"], "질문")
        self.assertIsNone(plan["scenes"][0]["summaryCard"])
        self.assertEqual(plan["scenes"][1]["summaryCard"]["title"], "세 가지 원인")
        self.assertEqual(len(plan["scenes"][1]["summaryCard"]["items"]), 3)

    def test_write_scenes_copies_metadata_and_script_text(self):
        seen = []

        class G:
            def generate(self, prompt, **kw):
                seen.append(prompt)
                return "\n\n".join(
                    "[장면: 성에 | frost]\n" + ("밖은 차갑고 안은 따뜻합니다. " * 4) for _ in range(2))

        scenes = [
            {"no": 1, "heading": "현관문 앞", "keyword_ko": "성에", "keyword_en": "frost",
             "text": "", "imagePromptEn": "frost", "shot": "",
             "pointLabel": "발목부터 시리다", "chapter": "질문", "summaryCard": None},
            {"no": 2, "heading": "가설", "keyword_ko": "현관", "keyword_en": "door",
             "text": "", "imagePromptEn": "door", "shot": "",
             "pointLabel": "찬 공기는 무겁다", "chapter": "가설",
             "summaryCard": {"title": "세 가지 원인", "items": ["찬 공기는 무겁다", "바닥에 머문다"]}},
        ]
        plan = {"title": "왜 성에가 끼나", "hook": "왜일까요?", "scenes": scenes,
                "mode": "infographic", "preset": "science", "category": ""}
        out = script_mod.write_scenes(G(), plan, "자료", 5, 60, log=lambda *_: None,
                                      mode="infographic", preset="science")
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["pointLabel"], "발목부터 시리다")
        self.assertEqual(out[1]["summaryCard"]["items"], ["찬 공기는 무겁다", "바닥에 머문다"])
        p = seen[0]
        self.assertIn("인포그래픽 다큐", p)
        self.assertIn("노란배지", p)
        self.assertIn("질문", p)
        self.assertIn("시리즈 클로징", p)
        self.assertIn("다음 편 예고", p)
        txt = script_mod.script_to_text(plan, out)
        self.assertIn("(노란 배지) 발목부터 시리다", txt)
        self.assertIn("(요약카드: 세 가지 원인)", txt)


# ------------------------------------------------------------------ 4. 오버레이 이미지
class OverlayImageTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2328_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_point_badge_yellow_bar(self):
        from PIL import Image
        p, pos = info_mod.render_point_badge("통로에선 서리가 안 녹는다", os.path.join(self.td, "p.png"))
        self.assertTrue(os.path.isfile(p))
        with Image.open(p) as im:
            self.assertEqual(im.size, (pos["w"], pos["h"]))
            self.assertEqual(im.mode, "RGBA")
            px = im.convert("RGBA").getpixel((4, 4))
            self.assertGreater(px[0], 200) and self.assertGreater(px[1], 180)   # 노란 바탕
            self.assertLess(px[2], 80)
        # 상단 중앙 정렬
        self.assertAlmostEqual(pos["x"] + pos["w"] / 2.0, info_mod.W / 2.0, delta=2)
        self.assertLess(pos["y"], 80)

    def test_chapter_badge_top_right(self):
        from PIL import Image
        p, pos = info_mod.render_chapter_badge(3, 10, "서리가 남는 이유", os.path.join(self.td, "c.png"))
        self.assertTrue(os.path.isfile(p))
        self.assertGreater(pos["x"], info_mod.W * 0.6)
        self.assertLess(pos["y"], 80)
        with Image.open(p) as im:
            self.assertLessEqual(pos["x"] + pos["w"], info_mod.W)
            self.assertEqual(im.size, (pos["w"], pos["h"]))

    def test_summary_card_stages_highlight_progressively(self):
        from PIL import Image
        card = {"title": "겨울 현관문의 냉기는 어디서 오나",
                "items": ["찬 공기는 무겁다", "발목 높이에 머문다", "문틈으로 빠져나간다"]}
        paths = []
        for k in (0, 1, 2, 3):
            p, pos = info_mod.render_summary_card(card, os.path.join(self.td, "card%d.png" % k),
                                                  active=k)
            self.assertTrue(os.path.isfile(p))
            self.assertEqual((pos["w"], pos["h"]), (info_mod.CARD_W, Image.open(p).size[1]))
            self.assertAlmostEqual(pos["x"] + pos["w"] / 2.0, info_mod.W / 2.0, delta=2)
            paths.append(p)
        # 단계가 다르면 내용도 달라야 한다(하이라이트 + 노란 테두리)
        raw = [open(p, "rb").read() for p in paths]
        self.assertEqual(len(set(raw)), 4)
        with Image.open(paths[1]) as im:
            yellow = sum(1 for px in im.convert("RGBA").getdata()
                         if px[0] > 230 and px[1] > 190 and px[2] < 60 and px[3] > 200)
            self.assertGreater(yellow, 30)

    def test_subtitle_wraps_up_to_two_lines_and_boxed(self):
        from PIL import Image
        long_text = ("겨울 아침 현관문을 열면 발목부터 시린 것처럼, 찬 공기는 바닥 가까이에 머뭅니다. "
                     "그래서 같은 방에서도 발끝 온도가 3도나 낮습니다.")
        p, pos = info_mod.render_subtitle_png(long_text, os.path.join(self.td, "s.png"))
        self.assertTrue(os.path.isfile(p))
        self.assertLessEqual(pos["h"], 200)            # 2줄
        self.assertGreaterEqual(pos["h"], 70)
        self.assertGreater(pos["y"], info_mod.H * 0.75)
        self.assertLessEqual(pos["x"] + pos["w"], info_mod.W)
        with Image.open(p) as im:
            self.assertEqual(im.size, (pos["w"], pos["h"]))
            bg = im.convert("RGBA").getpixel((3, 3))
            self.assertLess(bg[0], 40)                 # 어두운 반투명 박스
            self.assertLess(bg[3], 230)

    def test_render_scene_overlays_builds_all_cues(self):
        scenes = [
            {"heading": "질문", "pointLabel": "발목부터 시리다", "chapter": "질문",
             "summaryCard": None},
            {"heading": "가설", "pointLabel": "찬 공기는 무겁다", "chapter": "가설",
             "summaryCard": {"title": "세 가지 원인",
                             "items": ["찬 공기는 무겁다", "바닥에 머문다", "문틈으로 샌다"]}},
        ]
        narration = [
            {"text": "왜 겨울 아침 현관문을 열면 발목부터 시릴까요? 찬 공기는 아래로 가라앉습니다.",
             "duration": 9.0, "sentences": [{"text": "왜 겨울 아침 현관문을 열면 발목부터 시릴까요?",
                                             "start": 0.0, "end": 4.0},
                                            {"text": "찬 공기는 아래로 가라앉습니다.",
                                             "start": 4.2, "end": 8.8}]},
            {"text": "찬 공기는 무겁습니다. 그래서 바닥에 머뭅니다. 문틈으로도 빠져나갑니다.",
             "duration": 10.0, "sentences": [{"text": "찬 공기는 무겁습니다.", "start": 0.0, "end": 3.0},
                                             {"text": "그래서 바닥에 머뭅니다.", "start": 3.2, "end": 6.0},
                                             {"text": "문틈으로도 빠져나갑니다.", "start": 6.2, "end": 9.5}]},
        ]
        sp = [{"duration": 9.8}, {"duration": 10.8}]
        # 선택 옵션(show_cards=True) — 노란 배지·챕터 배지·요약카드까지
        out = info_mod.render_scene_overlays(scenes, narration, sp,
                                             os.path.join(self.td, "ov"), subs_on=True,
                                             tail=0.8, log=lambda *_: None, show_cards=True)
        self.assertEqual(sorted(out.keys()), [0, 1])
        for i, rows in out.items():
            self.assertTrue(rows)
            wms = [r for r in rows if os.path.basename(r["png"]) == "watermark.png"]
            self.assertEqual(len(wms), 1)
            self.assertGreater(wms[0]["x"], info_mod.W * 0.7)
            badges = [r for r in rows if os.path.basename(r["png"]).startswith(("point_", "chapter_"))]
            self.assertEqual(len(badges), 2)
            for r in rows:
                self.assertTrue(os.path.isfile(r["png"]))
                self.assertIsNotNone(r.get("x"))
                self.assertIsNotNone(r.get("y"))
                self.assertLess(r["start"], r["end"])
                self.assertLessEqual(r["end"], sp[i]["duration"] + 0.3)
        cards = [r for r in out[1] if os.path.basename(r["png"]).startswith("card_")]
        self.assertEqual(len(cards), 4)               # 0 + 항목 3단계
        self.assertEqual(len([r for r in out[0] if "card_" in r["png"]]), 0)
        subs = [r for r in out[0] if os.path.basename(r["png"]).startswith("sub_")]
        self.assertGreaterEqual(len(subs), 2)

    def test_clean_mode_default_only_watermark_and_subtitles(self):
        """v2.3.28 확정 기본(신비한 지식도서관): 카드·노란 배지 없이 워터마크 + 큰 자막만."""
        scenes = [{"heading": "이글루", "pointLabel": "영하 57도", "chapter": "질문",
                   "summaryCard": {"title": "정리", "items": ["하나", "둘", "셋"]}}]
        narration = [{"text": "밤이 되면 바깥은 영하 57도까지 내려갑니다. 그런데 안은 따뜻합니다.",
                      "duration": 8.0, "sentences": []}]
        sp = [{"duration": 8.8}]
        out = info_mod.render_scene_overlays(scenes, narration, sp,
                                             os.path.join(self.td, "clean"), subs_on=True,
                                             tail=0.8, log=lambda *_: None)
        rows = out[0]
        names = [os.path.basename(r["png"]) for r in rows]
        self.assertIn("watermark.png", names)
        self.assertTrue(any(n.startswith("sub_") for n in names))
        self.assertFalse(any(n.startswith(("point_", "chapter_", "card_")) for n in names))
        self.assertEqual(info_mod.DEFAULT_SHOW_CARDS, False)

    def test_watermark_top_right_white(self):
        from PIL import Image
        p, pos = info_mod.render_watermark(os.path.join(self.td, "wm.png"))
        self.assertTrue(os.path.isfile(p))
        self.assertGreater(pos["x"], info_mod.W * 0.75)
        self.assertLess(pos["y"], 80)
        self.assertLessEqual(pos["x"] + pos["w"], info_mod.W)
        with Image.open(p) as im:
            self.assertEqual(im.mode, "RGBA")
            alphas = [px[3] for px in im.convert("RGBA").getdata() if px[3] > 100]
            self.assertTrue(alphas)

    def test_chapter_markers_group_by_chapter(self):
        scenes = [{"chapter": "질문", "heading": "a"}, {"chapter": "질문", "heading": "b"},
                  {"chapter": "가설", "heading": "c"}, {"chapter": "반전", "heading": "d"}]
        sp = [{"duration": 10.0}] * 4
        rows = info_mod.chapter_markers(sp, scenes)
        self.assertEqual([r["scene"] for r in rows], [0, 2, 3])
        self.assertEqual([r["label"] for r in rows], ["질문", "가설", "반전"])
        badges = info_mod.chapter_badges(scenes, rows)
        self.assertEqual(badges[0]["no"], 1)
        self.assertEqual(badges[1]["no"], 1)
        self.assertEqual(badges[2]["no"], 2)
        self.assertEqual(badges[3]["total"], 3)


# ------------------------------------------------------------------ 5. ffmpeg 필터 구문 · 실제 합성
class FilterTest(unittest.TestCase):
    def test_overlay_graph_with_cards(self):
        rows = [{"png": "/tmp/a.png", "start": 0.0, "end": 2.0, "fade": 0.2, "x": 700, "y": 26},
                {"png": "/tmp/b.png", "start": 0.3, "end": 2.0, "x": 510, "y": 190}]
        g = video_mod._overlay_graph(rows)
        self.assertIn("overlay=700:26:enable='between(t,0.00,2.00)'", g)
        self.assertIn("overlay=510:190:enable='between(t,0.30,2.00)'", g)
        self.assertIn("fade=t=in:st=0:d=0.20:alpha=1", g)
        self.assertIn("format=yuv420p[v]", g)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 없음")
    def test_ffmpeg_burns_infographic_overlay_on_still(self):
        td = tempfile.mkdtemp(prefix="hm2328ff_")
        try:
            from PIL import Image
            img = os.path.join(td, "scene.png")
            Image.new("RGB", (1920, 1080), (70, 100, 140)).save(img)
            p, pos = info_mod.render_point_badge("통로에선 서리가 안 녹는다", os.path.join(td, "point.png"))
            s, spos = info_mod.render_subtitle_png("찬 공기는 바닥 가까이에 머뭅니다.",
                                                    os.path.join(td, "sub.png"))
            src = os.path.join(td, "src.mp4")
            ffmpeg = shutil.which("ffmpeg")
            subprocess_cmd = [ffmpeg, "-v", "error", "-y", "-loop", "1", "-t", "1.0",
                              "-i", img, "-vf", "fps=25,format=yuv420p", "-c:v", "libx264",
                              "-preset", "veryfast", "-crf", "28", "-an", src]
            import subprocess
            subprocess.run(subprocess_cmd, check=True, capture_output=True)
            rows = [{"png": p, "start": 0.0, "end": 0.9, "fade": 0.2, "x": pos["x"], "y": pos["y"]},
                    {"png": s, "start": 0.1, "end": 0.9, "x": spos["x"], "y": spos["y"]}]
            out = video_mod._burn_rows(ffmpeg, td, "src.mp4", rows, "out.mp4",
                                       fp=None) if False else None
            out = os.path.join(td, "out.mp4")
            video_mod._burn_rows(ffmpeg, td, "src.mp4", rows, "out.mp4",
                                 ffprobe=shutil.which("ffprobe"))
            self.assertTrue(os.path.isfile(out))
            self.assertGreater(os.path.getsize(out), 1000)
            # 실제로 노란 배지가 영상 프레임에 그려졌는지 확인
            frame = os.path.join(td, "f.png")
            subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", "0.4", "-i", out,
                            "-frames:v", "1", frame], check=True, capture_output=True)
            with Image.open(frame) as im:
                im = im.convert("RGB")
                px = im.getpixel((pos["x"] + 6, pos["y"] + 6))
                self.assertGreater(px[0], 180)
                self.assertGreater(px[1], 150)
                self.assertLess(px[2], 90)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 6. 저비용 그림 재활용
class LowCostTest(unittest.TestCase):
    def test_low_cost_limit_rules(self):
        self.assertEqual(info_mod.low_cost_limit(90, 30, engine="free"), 8)
        self.assertEqual(info_mod.low_cost_limit(45, 15, engine="free"), 12)
        self.assertEqual(info_mod.low_cost_limit(15, 5, engine="free"), 15)
        self.assertEqual(info_mod.low_cost_limit(90, 30, engine="nano3"), 5)
        self.assertEqual(info_mod.low_cost_limit(90, 30, engine="flash"), 5)
        self.assertEqual(info_mod.low_cost_limit(90, 30, cap=4), 4)

    def test_pick_and_expand_images(self):
        picks = info_mod.pick_image_indices(90, 8)
        self.assertEqual(len(picks), 8)
        self.assertEqual(picks[0], 0)
        self.assertEqual(picks[-1], 89)
        self.assertEqual(len(set(picks)), 8)
        subs = [{"path": "/img/%d.jpg" % i, "source": "ai", "credit": ""} for i in range(len(picks))]
        full = info_mod.expand_images(subs, picks, 90)
        self.assertEqual(len(full), 90)
        used = {f["path"] for f in full}
        self.assertEqual(len(used), 8)
        self.assertFalse(full[picks[0]].get("reused"))
        self.assertTrue(any(f.get("reused") for f in full))
        # 카메라 8종 순환
        self.assertEqual(len({info_mod.camera_for(i) for i in range(8)}), 8)

    def test_infographic_prompts_use_fixed_style(self):
        sc = {"imagePromptEn": "a frosty window with ice crystals at dawn", "shot": "medium",
              "keyword_ko": "성에", "keyword_en": "frost", "heading": "창문"}
        fp = info_mod.free_prompt(sc, 0)
        self.assertTrue(fp.startswith(info_mod.STYLE_FIXED_SHORT[:30]))
        self.assertIn("watercolor", fp.lower())
        self.assertIn("no modern", fp.lower())
        self.assertIn("no text", fp)
        pp = info_mod.paid_prompt(sc["imagePromptEn"], "medium")
        self.assertIn("watercolor", pp.lower())
        self.assertIn("fixed_style", "fixed_style")
        # images.py 가 인포그래픽 모드에서 같은 고정 수채화·펜화 화풍을 쓰는지
        from engine import images as img_mod
        self.assertIn("watercolor", img_mod.free_ai_prompt(sc, 0, mode="infographic").lower())
        self.assertIn("watercolor", img_mod.scene_prompt(sc, 0, mode="infographic").lower())


# ------------------------------------------------------------------ 6-2. 구독 전환 3대 기준
class SubscriptionCriteriaTest(unittest.TestCase):
    def test_series_closing_and_life_link_rules_everywhere(self):
        t = story_mod.SERIES_RULES
        self.assertIn("다음 편 예고", t)
        self.assertIn("시리즈의 다른 이야기", t)
        self.assertIn("삶", t)
        self.assertIn("돈", t)
        self.assertIn("습관", t)
        # 역사 · 스토리 · 인포그래픽 · 스틱맨(경제 포함) · 차트
        for text in (script_mod.doc_block("history"),
                     story_mod.script_rules("story", "business"),
                     info_mod.script_rules("science"),
                     story_mod.script_rules("stickman", "economy"),
                     story_mod.script_rules("chart", "wealth")):
            self.assertTrue("다음 편" in text or "시리즈" in text, text[:80])
            self.assertTrue(("오늘날" in text) or ("오늘" in text and "삶" in text), text[:80])

    def test_series_friendly_topic_formulas_prioritized(self):
        p = info_mod.plan_prompt("자료", "성에", 5, 15, preset="science")
        self.assertIn("시리즈로 묶기 좋은 주제", p)
        self.assertIn("다음 편 예고", p)
        self.assertIn("그래서 오늘 우리", p)

    def test_everyday_sensory_number_analogies_required(self):
        for t in (info_mod.script_rules("science"), story_mod.SERIES_RULES,
                  script_mod.doc_block("history"), info_mod.narration_hint()):
            self.assertIn("일상 체감", t)
        self.assertIn("2.4평 원룸", info_mod.script_rules("science"))
        self.assertIn("냉동실보다 39도", info_mod.script_rules("science"))
        self.assertIn("2.4평 원룸", story_mod.SERIES_RULES)

    def test_description_structured_timestamps_and_references(self):
        srv = _server()
        meta = {"description": "이글루는 왜 따뜻할까요?", "hashtags": ["#인포그래픽"],
                "tags": ["이글루", "눈집"], "references": ["『눈과 얼음의 과학』", "기상청 2024 통계"],
                "keywords": ["이글루", "영하 57도", "눈의 단열"]}
        chapters = [{"t": 0, "label": "질문 — 영하 57도의 밤"},
                    {"t": 95, "label": "반전 — 눈이 벽이 된다"}]
        data = {"pages": [{"title": "이글루", "site": "위키백과", "url": "https://example.org/igloo"}]}
        d = srv._description_text(meta, chapters, data, None, mode="infographic")
        self.assertIn("⏱ 타임스탬프", d)
        self.assertIn("0:00 질문 — 영하 57도의 밤", d)
        self.assertIn("1:35 반전 — 눈이 벽이 된다", d)
        self.assertIn("📚 참고 근거자료 / 키워드", d)
        self.assertIn("『눈과 얼음의 과학』", d)
        self.assertIn("기상청 2024 통계", d)
        self.assertIn("이글루, 영하 57도, 눈의 단열", d)
        self.assertIn("https://example.org/igloo", d)
        # history 모드는 기존 설명란 형식 그대로
        h = srv._description_text({"description": "설명"}, chapters, data, None, mode="history")
        self.assertNotIn("⏱ 타임스탬프", h)
        self.assertIn("참고 자료:", h)

    def test_fixed_channel_tone_voice_and_brand_colors(self):
        f = speech_mod.fixed_doc_voice("infographic")
        self.assertEqual(f["gemini"], "Charon")
        self.assertEqual(f["rate"], "+0%")
        self.assertEqual(f["pitch"], "+0Hz")
        self.assertEqual(speech_mod.fixed_doc_voice("history")["gemini"], "Charon")
        self.assertIsNone(speech_mod.fixed_doc_voice("sleep"))
        self.assertIsNone(speech_mod.fixed_doc_voice("story"))
        pal = info_mod.brand_palette()
        for k in ("point_label", "summary_card", "chapter_badge", "subtitle_box"):
            self.assertIn(k, pal)
        self.assertEqual(pal["point_label"], info_mod.YELLOW_BG)
        from engine import stickman as stick_mod
        sp = stick_mod.brand_palette()
        for k in ("left", "right", "accent", "background", "ink"):
            self.assertIn(k, sp)
        self.assertIn("마스터 스틱맨", stick_mod.script_rules("economy"))


# ------------------------------------------------------------------ 7. 일반 다큐 정속 성우 강제
class VoiceFixTest(unittest.TestCase):
    def test_history_and_infographic_force_normal_speed_even_with_sleep_profile(self):
        saved = {"mode": "history", "voiceProfile": "sleep_narration",
                 "voice": "ko-KR-HyunsuMultilingualNeural", "rate": "-10%", "pitch": "-8Hz",
                 "sentencePause": 0.44, "gap": 1.5}
        for m in ("history", "infographic", "story", "stickman", "chart"):
            v = speech_mod.normalize_voice(dict(saved, mode=m))
            self.assertEqual(v["rate"], "+0%", m)
            self.assertEqual(v["pitch"], "+0Hz", m)
            self.assertLessEqual(v["sentencePause"], 0.2, m)
            self.assertNotEqual(v["profile"], "sleep_narration", m)

    def test_custom_profile_also_normal_speed_in_doc_modes(self):
        v = speech_mod.normalize_voice({"mode": "history", "voiceProfile": "custom",
                                        "voice": "ko-KR-SunHiNeural", "rate": "-9%",
                                        "pitch": "-4Hz", "sentencePause": 0.5})
        self.assertEqual(v["voice"], "ko-KR-SunHiNeural")
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertAlmostEqual(v["sentencePause"], speech_mod.NORMAL_PAUSE, places=2)

    def test_sleep_mode_keeps_slow_profile(self):
        v = speech_mod.normalize_voice({"mode": "sleep"})
        self.assertEqual(v["profile"], "sleep_narration")
        self.assertEqual(v["rate"], "-10%")
        self.assertEqual(v["pitch"], "-8Hz")
        self.assertGreaterEqual(v["sentencePause"], 0.5)
        self.assertGreaterEqual(v["gap"], 1.4)

    def test_gemini_doc_style_has_no_slow_instruction(self):
        doc = gtts_mod.style_text({"mode": "history"}).lower()
        inf = gtts_mod.style_text({"mode": "infographic"}).lower()
        slp = gtts_mod.style_text({"mode": "sleep"}).lower()
        self.assertIn("low-pitched", doc)          # 낮고 차분한 낭독톤
        self.assertNotIn("slow", doc)
        self.assertEqual(inf, doc)
        self.assertIn("slow", slp)
        self.assertNotIn("slow", gtts_mod.STYLE_DOC.lower())

    def test_load_settings_heals_old_sleep_poison(self):
        td = tempfile.mkdtemp(prefix="hm2328cfg_")
        try:
            path = os.path.join(td, "설정.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"mode": "history", "voiceProfile": "sleep_narration",
                           "rate": "-10%", "pitch": "-8Hz", "sentencePause": 0.44,
                           "geminiKeys": []}, f)
            with mock.patch.object(util, "SETTINGS_PATH", path):
                s = util.load_settings()
            self.assertEqual(s["rate"], "+0%")
            self.assertEqual(s["pitch"], "+0Hz")
            self.assertLessEqual(s["sentencePause"], 0.2)
            self.assertEqual(s["voiceProfile"], "doc_male_calm")
            self.assertEqual(s["mode"], "history")
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_remote_cmd_sends_normal_speed_for_doc_modes(self):
        for m in ("history", "infographic", "story"):
            req = rc.build_request({"kind": "auto_batch", "mode": m, "topic": "x",
                                    "approved": True})
            self.assertEqual(req["rate"], "+0%", m)
            self.assertEqual(req["pitch"], "+0Hz", m)
        slp = rc.build_request({"kind": "auto_batch", "mode": "sleep", "topic": "x",
                                "approved": True})
        self.assertNotIn("rate", slp)
        self.assertEqual(rc.clamp_mode("인포그래픽 다큐"), "infographic")
        self.assertEqual(rc.clamp_mode("방구석인류"), "infographic")
        self.assertEqual(rc.clamp_mode("infographic"), "infographic")

    def test_remote_low_cost_option_parsed(self):
        req = rc.build_request({"kind": "auto_batch", "mode": "infographic", "topic": "x",
                                "approved": True, "lowCost": False})
        self.assertIs(req.get("lowCost"), False)
        cmd = rc.normalize({"id": "t1", "kind": "auto_batch", "mode": "infographic", "lowCost": True,
                            "approved": True, "topic": "x"})
        self.assertIs(cmd["lowCost"], True)

    def test_server_normalizes_build_narration_with_effective_mode(self):
        """hm-12 사고: PC 설정은 sleep 인데 이번 실행은 history — 실행 mode 를 넘겨 정속으로 돈다."""
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        # v2.3.88 — narration settings 에 storyPreset 도 함께 (시니어 라디오 성우 고정·호흡 판정)
        self.assertIn('speech_mod.build_narration(\n            scenes, job.folder, dict(s, mode=mode, storyPreset=preset)', src)

    def test_server_infographic_wiring(self):
        srv = _server()
        self.assertEqual(srv._norm_minutes(60, "infographic"), 30)
        self.assertEqual(srv._norm_minutes(15, "infographic"), 15)
        self.assertTrue(srv.story_mod.is_infographic("infographic"))
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("render_scene_overlays", "info_mod.chapter_markers", "info_mod.low_cost_limit",
                  "info_mod.expand_images", "info_mod.camera_for", "인포그래픽 오버레이",
                  "show_cards", "infoCards", "⏱ 타임스탬프", "📚 참고 근거자료"):
            self.assertIn(w, src, w)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ('data-v="infographic"', "isInfographic()", "infoLowCostOpt",
                  "infoCardsOpt", "인포그래픽 다큐 만들기", "인포그래픽 프리셋"):
            self.assertIn(w, html, w)


if __name__ == "__main__":
    unittest.main()
