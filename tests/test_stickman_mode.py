# -*- coding: utf-8 -*-
"""v2.3.1 — 🏃 스틱맨 비교·설명 모드 + 🤗 Hugging Face 무료 고화질(FLUX.1-schnell) 연동 시험.

핵심 약속을 시험으로 고정한다.
 · 스틱맨은 AI 그림을 한 장도 부르지 않는다(외부 요청 0) → 0원, 인터넷 없이도 프레임이 나온다.
 · 프레임은 1920×1080(롱폼 좌우 2분할) · 1080×1920(쇼츠 상하 2분할)이고, 빨강/파랑 배너가 실제로 찍힌다.
 · 2배로 그린 뒤 줄이므로 선·글씨가 뭉개지지 않는다(가장자리 대비가 살아 있다).
 · Hugging Face 는 검증된 Gradio Space 경로(POST infer → SSE complete → 파일 다운로드)로만 부른다.
   router.huggingface.co 는 무료 계정에서 410/402 라 쓰지 않는다.
"""
import io
import json
import os
import shutil
import tempfile
import unittest

from PIL import Image

from engine import cost as cost_mod
from engine import images as img_mod
from engine import script as script_mod
from engine import stickman as st_mod
from engine import story as story_mod
from engine import subtitle as sub_mod
from engine import util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _png_bytes(w=1024, h=576, color=(200, 30, 30)):
    """단색이 아닌 가짜 '그림' 바이트(색 대비가 있어야 저장 검사를 통과한다)."""
    from PIL import ImageDraw
    im = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(im)
    for i in range(0, w, 64):
        d.rectangle([i, 0, i + 32, h], fill=(20 + (i // 64) * 20, 120, 200))
    d.ellipse([w // 3, h // 4, w * 2 // 3, h * 3 // 4], fill=(250, 220, 40))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


class _Resp:
    """urlopen 대역 — with 문과 줄 단위 반복(SSE)을 모두 지원."""

    def __init__(self, body=b"", headers=None, lines=None):
        self._body = body
        self.headers = headers or {"Content-Type": "application/json"}
        self._lines = list(lines or [])

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        for ln in self._lines:
            yield ln if isinstance(ln, bytes) else ln.encode("utf-8")


class ModeTest(unittest.TestCase):
    def test_modes_three_and_text_mode(self):
        # v2.3.23 — 🌙 수면 낭독(sleep) · 📊 랭킹 차트(chart) 모드가 나란히 붙었다
        # v2.3.28 — 📋 인포그래픽 다큐(infographic) 모드가 여섯 번째로 붙었다
        # v2.3.29 — 💪 건강·운동 도표(health · 건강창고) 모드가 일곱 번째로 붙었다
        # v2.3.34 — 📚 교양·철학 만화 정리(essay) 모드가 여덟 번째로 붙었다
        self.assertEqual(story_mod.MODES, ("history", "story", "stickman", "sleep", "chart", "infographic", "health", "essay"))
        self.assertEqual(story_mod.normalize_mode("stickman"), "stickman")
        self.assertEqual(story_mod.normalize_mode("STICKMAN"), "stickman")
        self.assertTrue(story_mod.is_stickman("stickman"))
        self.assertFalse(story_mod.is_stickman("story"))
        self.assertTrue(story_mod.is_text_mode("stickman"))
        self.assertTrue(story_mod.is_text_mode("story"))
        self.assertFalse(story_mod.is_text_mode("history"))

    def test_token_and_folder_are_separate(self):
        self.assertEqual(story_mod.MODE_TOKEN["stickman"], "youtube_token_stickman.json")
        self.assertEqual(story_mod.MODE_DIR["stickman"], "스틱맨")
        self.assertEqual(len(set(story_mod.MODE_TOKEN.values())), 8)   # v2.3.34: essay 추가
        self.assertEqual(story_mod.MODE_EMOJI["stickman"], "🏃")

    def test_presets_at_least_three(self):
        self.assertGreaterEqual(len(st_mod.PRESETS), 3)
        for key in ("habit", "money", "boss"):
            self.assertIn(key, st_mod.PRESETS)
            self.assertTrue(st_mod.PRESETS[key]["topicHints"])
            self.assertIn("vs", st_mod.PRESETS[key]["label"])
        self.assertEqual(st_mod.normalize_preset("nope"), st_mod.DEFAULT_PRESET)
        self.assertEqual(story_mod.normalize_preset("money", "stickman"), "money")
        self.assertEqual(story_mod.normalize_preset("", "stickman"), "habit")
        self.assertEqual(story_mod.normalize_preset("money", "history"), "")

    def test_preset_list_and_hints_per_mode(self):
        keys = [p["key"] for p in story_mod.preset_list("stickman")]
        self.assertIn("money", keys)
        story_keys = [p["key"] for p in story_mod.preset_list("story")]
        self.assertIn("issue", story_keys)
        self.assertEqual(story_mod.preset_list("history"), [])
        self.assertTrue(story_mod.topic_hints("stickman", "money"))
        self.assertEqual(story_mod.topic_hints("history"), [])

    def test_notices_explain_gauges_not_statistics(self):
        text = " ".join(story_mod.notices("stickman"))
        self.assertIn("게이지", text)
        self.assertIn("통계", text)
        self.assertIn("일러스트", " ".join(story_mod.notices("stickman")))
        self.assertIn("일러스트", story_mod.ai_notice("stickman"))
        self.assertEqual(story_mod.notices("history"), [])

    def test_first_comment_asks_the_side(self):
        body = story_mod.first_comment("stickman", "제목", "url", "habit")
        self.assertIn("왼쪽", body)
        self.assertNotIn("구독", body)
        money = story_mod.first_comment("stickman", "", "", "money")
        self.assertIn("월급날", money)


class SceneSpecTest(unittest.TestCase):
    def test_reads_nested_left_right(self):
        scene = {"heading": "아침 7시",
                 "left": {"caption": "알람 다섯 번", "face": "angry", "prop": "sweat",
                          "gauge": {"label": "스트레스", "value": 92}},
                 "right": {"caption": "한 번에 기상", "face": "smile", "prop": "clock",
                           "gauge": {"label": "여유", "value": 82}}}
        spec = st_mod.scene_spec(scene, 0, "habit")
        self.assertEqual(spec["left"]["caption"], "알람 다섯 번")
        self.assertEqual(spec["left"]["face"], "angry")
        self.assertEqual(spec["left"]["prop"], "sweat")
        self.assertEqual(spec["left"]["gaugeValue"], 92)
        self.assertEqual(spec["right"]["gaugeLabel"], "여유")
        self.assertEqual(spec["banner"], "아침 7시")

    def test_reads_flat_ai_keys_and_korean_face(self):
        scene = {"heading": "월급날", "leftCaption": "카드부터 긁음", "leftFace": "화남",
                 "leftProp": "돈다발", "leftGaugeLabel": "잔고", "leftGaugeValue": "90%",
                 "rightCaption": "50만 원 먼저 이체", "rightFace": "집중",
                 "rightGaugeValue": 80}
        spec = st_mod.scene_spec(scene, 1, "money")
        self.assertEqual(spec["left"]["face"], "angry")
        self.assertEqual(spec["left"]["prop"], "money")
        self.assertEqual(spec["left"]["gaugeValue"], 90)
        self.assertEqual(spec["right"]["face"], "focus")
        self.assertEqual(spec["right"]["gaugeValue"], 80)
        self.assertEqual(spec["left"]["label"], "다 쓰는 사람")

    def test_missing_everything_still_makes_two_cards(self):
        spec = st_mod.scene_spec({"heading": "10년 뒤"}, 2, "boss")
        self.assertEqual(spec["left"]["label"], "혼자 다 하는 사장")
        self.assertEqual(spec["right"]["label"], "시스템 굴리는 사장")
        self.assertTrue(0 <= spec["left"]["gaugeValue"] <= 100)
        self.assertTrue(0 <= spec["right"]["gaugeValue"] <= 100)
        self.assertNotEqual(spec["left"]["caption"], "")

    def test_face_six_kinds_and_clamped(self):
        for face in st_mod.FACES:
            self.assertEqual(st_mod.face_of(face), face)
        self.assertEqual(len(st_mod.FACES), 6)
        spec = st_mod.scene_spec({"heading": "x", "leftGaugeValue": 300, "rightGaugeValue": -5},
                                 0, "habit")
        self.assertEqual(spec["left"]["gaugeValue"], 100)
        self.assertEqual(spec["right"]["gaugeValue"], 0)

    def test_plan_labels_override_preset(self):
        spec = st_mod.scene_spec({"heading": "10년"}, 0, "asset",
                                 {"leftLabel": "월세", "rightLabel": "자가"})
        self.assertEqual((spec["left"]["label"], spec["right"]["label"]), ("월세", "자가"))

    def test_fallback_plan_covers_every_scene(self):
        plan = st_mod.fallback_plan("테스트", 7, "habit")
        self.assertEqual(len(plan["scenes"]), 7)
        for sc in plan["scenes"]:
            self.assertTrue(sc["leftCaption"] and sc["rightCaption"])
            self.assertIn(st_mod.face_of(sc["leftFace"]), st_mod.FACES)


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _spec(self):
        return st_mod.scene_spec({
            "heading": "아침 7시", "leftCaption": "알람 다섯 번", "leftFace": "angry",
            "leftProp": "sweat", "leftGaugeLabel": "스트레스", "leftGaugeValue": 92,
            "rightCaption": "한 번에 일어남", "rightFace": "smile", "rightProp": "clock",
            "rightGaugeLabel": "여유", "rightGaugeValue": 82}, 0, "habit")

    def test_frames_are_full_hd_and_vertical(self):
        wide = os.path.join(self.tmp, "w.png")
        short = os.path.join(self.tmp, "s.png")
        st_mod.render_pair(self._spec(), wide, short, "같은 아침, 다른 10년")
        with Image.open(wide) as im:
            self.assertEqual(im.size, (1920, 1080))
        with Image.open(short) as im:
            self.assertEqual(im.size, (1080, 1920))

    def test_banner_colors_are_rendered(self):
        p = os.path.join(self.tmp, "w.png")
        st_mod.render_frame(self._spec(), p, "wide", "t")
        with Image.open(p).convert("RGB") as im:
            red = im.getpixel((200, 160))
            blue = im.getpixel((1920 - 200, 160))
        self.assertGreater(red[0], 150)
        self.assertGreater(blue[2], 150)

    def test_lines_are_sharp_not_blurred(self):
        """2배 슈퍼샘플링 확인 — 검은 선 가장자리 대비가 살아 있어야 한다."""
        p = os.path.join(self.tmp, "w.png")
        st_mod.render_frame(self._spec(), p, "wide", "t")
        with Image.open(p).convert("L") as im:
            row = [im.getpixel((x, 1080 // 2)) for x in range(0, 1920, 2)]
        dark = sum(1 for v in row if v < 60)
        self.assertGreater(dark, 5)                      # 스틱맨 선이 있다
        self.assertGreater(max(row) - min(row), 180)     # 흰 바탕과 검은 선의 대비

    def test_long_text_does_not_crash_or_overflow(self):
        spec = self._spec()
        spec["left"]["caption"] = "아주 긴 설명 문장이 들어와도 카드 안에서 줄여 그립니다"
        spec["left"]["label"] = "왼쪽 사람을 아주 길게 부르는 이름"
        p = os.path.join(self.tmp, "w.png")
        st_mod.render_frame(spec, p, "wide", "제목도 아주 길게 들어오는 경우의 제목입니다")
        self.assertTrue(os.path.getsize(p) > 20000)

    def test_render_is_fast_enough(self):
        import time
        t0 = time.time()
        st_mod.render_pair(self._spec(), os.path.join(self.tmp, "w.png"),
                           os.path.join(self.tmp, "s.png"), "t")
        self.assertLess(time.time() - t0, 3.0)           # 장면당 1초 미만(2장 합쳐 3초 미만)

    def test_build_image_plan_makes_both_sizes_without_network(self):
        old = img_mod._fetch_ai
        called = {"n": 0}

        def boom(*a, **k):
            called["n"] += 1
            raise AssertionError("스틱맨 모드는 외부 그림 요청을 하면 안 됩니다")

        img_mod._fetch_ai = boom
        try:
            scenes = [{"heading": "장면 %d" % i, "leftCaption": "왼쪽", "rightCaption": "오른쪽"}
                      for i in range(3)]
            out = st_mod.build_image_plan(scenes, self.tmp, log=lambda *_: None,
                                          plan={"title": "제목"}, preset="habit")
        finally:
            img_mod._fetch_ai = old
        self.assertEqual(called["n"], 0)
        self.assertEqual(len(out), 3)
        for row in out:
            self.assertEqual(row["source"], "stickman")
            self.assertTrue(os.path.isfile(row["path"]))
            self.assertTrue(os.path.isfile(row["vertical"]))
            with Image.open(row["vertical"]) as im:
                self.assertEqual(im.size, (1080, 1920))


class VerticalShortsTest(unittest.TestCase):
    def test_vertical_plan_stops_at_limit(self):
        frames = [{"path": "a.png", "vertical": "av.png"}, {"path": "b.png", "vertical": "bv.png"},
                  {"path": "c.png", "vertical": "cv.png"}]
        plan = st_mod.vertical_plan(frames, [12.0, 25.0, 20.0], max_sec=32.0)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["image"], "av.png")
        plan2 = st_mod.vertical_plan(frames, [10.0, 10.0, 10.0], max_sec=25.0)
        self.assertEqual(len(plan2), 2)

    def test_shorts_cues_vertical_size(self):
        tmp = tempfile.mkdtemp()
        try:
            cues = sub_mod.build_cues([{"text": "왼쪽 사람은 알람을 다섯 번 끕니다.", "duration": 4.0}])
            rows = sub_mod.render_scene_pngs(cues["scenes"], tmp, prefix="s",
                                             w=1080, h=1920, size=44, margin_v=40)
            self.assertTrue(rows and rows[0])
            with Image.open(rows[0][0]["png"]) as im:
                self.assertEqual(im.size, (1080, 1920))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ScriptTest(unittest.TestCase):
    def test_plan_prompt_is_comparison_schema(self):
        p = script_mod._plan_prompt("자료", "습관", 5, 10, "", "", "stickman", "habit")
        for key in ("leftCaption", "rightCaption", "leftFace", "leftGaugeValue", "scenes"):
            self.assertIn(key, p)
        self.assertIn("왼쪽", p)
        self.assertIn("감사합니다", p)          # '쓰지 않는다' 규칙이 들어 있다
        self.assertIn("예를 들어", p)           # 예시 계산 규칙

    def test_plan_scenes_keeps_compare_fields(self):
        class FakeG:
            def generate(self, *a, **k):
                return json.dumps({"title": "같은 하루", "hook": "왜 갈렸을까요?",
                                   "leftLabel": "화내는 사람", "rightLabel": "웃는 사람",
                                   "scenes": [{"heading": "아침 7시", "leftCaption": "알람 다섯 번",
                                               "leftFace": "angry", "leftGaugeLabel": "스트레스",
                                               "leftGaugeValue": 90, "rightCaption": "한 번에 기상",
                                               "rightFace": "smile", "rightGaugeValue": 85}
                                              for _ in range(3)]}, ensure_ascii=False)

        plan = script_mod.plan_scenes(FakeG(), "자료", "습관", 5, 3, log=lambda *_: None,
                                      mode="stickman", preset="habit")
        self.assertEqual(plan["leftLabel"], "화내는 사람")
        self.assertEqual(plan["rightLabel"], "웃는 사람")
        self.assertEqual(plan["scenes"][0]["leftCaption"], "알람 다섯 번")
        self.assertEqual(plan["scenes"][0]["leftFace"], "angry")

    def test_plan_scenes_falls_back_to_preset_scenes(self):
        class BrokenG:
            def generate(self, *a, **k):
                raise RuntimeError("JSON 깨짐")

        plan = script_mod.plan_scenes(BrokenG(), "자료", "습관", 5, 4, log=lambda *_: None,
                                      mode="stickman", preset="habit")
        self.assertEqual(len(plan["scenes"]), 4)
        self.assertTrue(plan["scenes"][0]["leftCaption"])

    def test_narration_hint_mentions_left_right(self):
        hint = st_mod.narration_hint()
        self.assertIn("왼쪽", hint)
        self.assertIn("오른쪽", hint)


class ServerWiringTest(unittest.TestCase):
    def setUp(self):
        import importlib
        import sys
        self.tmp = tempfile.mkdtemp()
        self.old_base = util.BASE
        util.BASE = self.tmp
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        self.srv = importlib.import_module("서버")

    def tearDown(self):
        util.BASE = self.old_base
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_has_stickman_block_and_presets(self):
        st = self.srv.state_payload()
        self.assertIn("stickman", st)
        self.assertGreaterEqual(len(st["stickman"]["presets"]), 3)
        self.assertIn("stickman", st["modePresets"])
        self.assertTrue(st["modePresets"]["stickman"])
        self.assertIn("hfTokenMasked", st)
        self.assertEqual(st["stickman"]["sizes"]["short"], [1080, 1920])
        tokens = [m["tokenFile"] for m in st["modes"]]
        self.assertIn("youtube_token_stickman.json", tokens)

    def test_estimate_is_free_for_stickman(self):
        est = cost_mod.estimate(5, "nano3", True, "free", mode="stickman")
        image = [p for p in est["parts"] if p["key"] == "image"][0]
        self.assertEqual(image["won"], 0)
        self.assertIn("스틱맨", image["label"])

    def test_credits_skip_stickman_frames(self):
        rows = [{"source": "stickman", "title": "스틱맨 1"}, {"source": "wikimedia", "title": "사진"}]
        got = self.srv._credits(rows)
        self.assertEqual([g["file"] for g in got], ["사진"])

    def test_description_uses_stickman_notice(self):
        desc = self.srv._description_text({"description": "설명"}, [], {}, [], mode="stickman")
        self.assertIn("게이지", desc)
        self.assertIn("일러스트", desc)

    def test_engine_validation(self):
        s = {"imageEngine": "free"}
        self.assertTrue(self.srv._engine_ok(s, "story"))
        s = {"imageEngine": "hf", "hfToken": ""}
        self.assertFalse(self.srv._engine_ok(s, "story"))
        self.assertIn("Hugging Face", self.srv._engine_error(s, "story"))
        s = {"imageEngine": "hf", "hfToken": "hf_x"}
        self.assertTrue(self.srv._engine_ok(s, "story"))
        self.assertTrue(self.srv._engine_ok({"imageEngine": "nano3"}, "stickman"))

    def test_make_meta_defaults_stickman_hashtags(self):
        class FailG:
            def __init__(self, *a, **k):
                pass

            def generate(self, *a, **k):
                raise RuntimeError("no ai")

        old = self.srv.script_mod.Gemini
        self.srv.script_mod.Gemini = FailG
        try:
            meta = self.srv._make_meta({"geminiKeys": ["k"]},
                                       {"title": "제목", "scenes": []}, [], {}, 5,
                                       mode="stickman", preset="habit")
        finally:
            self.srv.script_mod.Gemini = old
        self.assertIn("#스틱맨", meta["hashtags"])
        self.assertEqual(meta["playlist"], "스틱맨 비교")

    def test_ui_has_three_modes_and_hf_field(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        self.assertIn("data-v=\"stickman\"", html)
        self.assertIn("storyPresetSel", html)
        self.assertNotIn("stickPresetSel", html)      # 메인 화면에 전용 토글을 늘리지 않는다
        self.assertIn("hfToken", html)
        self.assertIn("hfMotionOpt", html)            # 움직임 토글은 설정 안에만
        self.assertIn("youtube_token_stickman.json", html)
        self.assertIn("'hf'", html)


class HuggingFacePayloadTest(unittest.TestCase):
    def test_payload_shape(self):
        p = img_mod.hf_payload("웹툰 장면", seed=0, width=1024, height=576, steps=4)
        d = p["data"]
        self.assertEqual(len(d), 6)
        self.assertEqual(d[0], "웹툰 장면")
        self.assertEqual(d[1], 0)
        self.assertTrue(d[2])                    # randomize_seed
        self.assertEqual(d[3:], [1024, 576, 4])
        p2 = img_mod.hf_payload("x", seed=1234)
        self.assertEqual(p2["data"][1], 1234)
        self.assertFalse(p2["data"][2])

    def test_submit_url_headers_and_event_id(self):
        seen = {}

        def fake(req, timeout=0):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["ctype"] = req.get_header("Content-type")
            seen["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp(json.dumps({"event_id": "ev123"}).encode())

        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = fake
        try:
            ev = img_mod.hf_submit("장면", "hf_tok", 0)
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertEqual(ev, "ev123")
        self.assertEqual(seen["url"], img_mod.HF_CALL_URL)
        self.assertEqual(seen["auth"], "Bearer hf_tok")
        self.assertIn("application/json", seen["ctype"])
        self.assertEqual(seen["body"]["data"][0], "장면")

    def test_router_endpoint_is_not_used(self):
        self.assertNotIn("router.huggingface.co", img_mod.HF_CALL_URL)
        self.assertTrue(img_mod.HF_CALL_URL.endswith("/gradio_api/call/infer"))

    def test_poll_parses_sse_complete(self):
        lines = ["event: generating", "data: null", "",
                 "event: complete",
                 "data: [{\"path\": \"x/image.webp\", \"url\": \"https://space/gradio_api/file=x/image.webp\"}]",
                 ""]

        def fake(req, timeout=0):
            return _Resp(b"", {"Content-Type": "text/event-stream"}, lines)

        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = fake
        try:
            url = img_mod.hf_poll("ev123", "hf_tok")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertEqual(url, "https://space/gradio_api/file=x/image.webp")

    def test_poll_builds_file_url_when_missing(self):
        lines = ["event: complete", "data: [{\"path\": \"abc/image.webp\"}]"]
        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = lambda *a, **k: _Resp(b"", {}, lines)
        try:
            url = img_mod.hf_poll("ev", "t")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertEqual(url, img_mod.HF_SPACE + "/gradio_api/file=abc/image.webp")

    def test_poll_error_event_is_retryable_and_quota_is_fatal(self):
        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = lambda *a, **k: _Resp(
            b"", {}, ["event: error", "data: internal error, try again"])
        try:
            with self.assertRaises(img_mod.HFError) as ctx:
                img_mod.hf_poll("ev", "t")
            self.assertFalse(ctx.exception.fatal)
        finally:
            img_mod.urllib.request.urlopen = old

        img_mod.urllib.request.urlopen = lambda *a, **k: _Resp(
            b"", {}, ["event: error", "data: You have exceeded your GPU quota"])
        try:
            with self.assertRaises(img_mod.HFError) as ctx2:
                img_mod.hf_poll("ev", "t")
            self.assertTrue(ctx2.exception.fatal)
        finally:
            img_mod.urllib.request.urlopen = old


class HuggingFaceFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_generate_saves_1080p_jpeg(self):
        def fake(req, timeout=0):
            if req.full_url.endswith("/infer"):
                return _Resp(json.dumps({"event_id": "e1"}).encode())
            if "/infer/e1" in req.full_url:
                return _Resp(b"", {}, ["event: complete",
                                       "data: [{\"url\": \"https://s/file=img.webp\"}]"])
            return _Resp(_png_bytes(), {"Content-Type": "image/webp"})

        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = fake
        try:
            p = img_mod.generate_hf_image("웹툰", os.path.join(self.tmp, "a.jpg"), "hf_x",
                                          log=lambda *_: None)
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertTrue(os.path.isfile(p))
        with Image.open(p) as im:
            self.assertEqual(im.size, (1920, 1080))

    def test_download_sends_authorization(self):
        seen = {}

        def fake(req, timeout=0):
            seen["auth"] = req.get_header("Authorization")
            return _Resp(_png_bytes(), {"Content-Type": "image/png"})

        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = fake
        try:
            raw = img_mod.hf_download("https://s/file=x.png", "hf_tok")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertEqual(seen["auth"], "Bearer hf_tok")
        self.assertTrue(raw.startswith(b"\x89PNG"))

    def test_retries_then_succeeds(self):
        calls = {"n": 0, "poll": 0}

        def fake(req, timeout=0):
            if req.full_url.endswith("/infer"):
                calls["n"] += 1
                return _Resp(json.dumps({"event_id": "e%d" % calls["n"]}).encode())
            if "/infer/e" in req.full_url:
                calls["poll"] += 1
                if calls["poll"] == 1:                 # 첫 진행 상태만 '혼잡'
                    return _Resp(b"", {}, ["event: error", "data: busy, try again"])
                return _Resp(b"", {}, ["event: complete",
                                       "data: [{\"url\": \"https://s/file=a.png\"}]"])
            return _Resp(_png_bytes(), {"Content-Type": "image/png"})

        old = img_mod.urllib.request.urlopen
        old_sleep = img_mod._ai_sleep
        img_mod.urllib.request.urlopen = fake
        img_mod._ai_sleep = lambda secs, stop=None: True
        try:
            p = img_mod.generate_hf_image("x", os.path.join(self.tmp, "b.jpg"), "hf_x",
                                          log=lambda *_: None)
        finally:
            img_mod.urllib.request.urlopen = old
            img_mod._ai_sleep = old_sleep
        self.assertTrue(os.path.isfile(p))
        self.assertGreaterEqual(calls["n"], 2)

    def test_fatal_token_error_does_not_retry(self):
        calls = {"n": 0}

        def fake(req, timeout=0):
            calls["n"] += 1
            raise img_mod.urllib.error.HTTPError(req.full_url, 401, "unauthorized", {}, None)

        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = fake
        try:
            with self.assertRaises(img_mod.HFError) as ctx:
                img_mod.generate_hf_image("x", os.path.join(self.tmp, "c.jpg"), "bad")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertTrue(ctx.exception.fatal)
        self.assertEqual(calls["n"], 1)

    def test_no_token_raises_fatal(self):
        with self.assertRaises(img_mod.HFError):
            img_mod.generate_hf_image("x", os.path.join(self.tmp, "d.jpg"), "")

    def test_hf_check_ok_and_401(self):
        old = img_mod.urllib.request.urlopen
        img_mod.urllib.request.urlopen = lambda *a, **k: _Resp(
            json.dumps({"name": "seongjae", "type": "user"}).encode())
        try:
            got = img_mod.hf_check("hf_x")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertTrue(got["ok"])
        self.assertEqual(got["name"], "seongjae")

        def unauthorized(*a, **k):
            raise img_mod.urllib.error.HTTPError("u", 401, "no", {}, None)

        img_mod.urllib.request.urlopen = unauthorized
        try:
            bad = img_mod.hf_check("bad")
        finally:
            img_mod.urllib.request.urlopen = old
        self.assertFalse(bad["ok"])
        self.assertIn("토큰", bad["error"])


class EngineBranchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _scenes(self, n=2):
        return [{"heading": "장면 %d" % i, "keyword_ko": "장면", "imagePromptEn": "a Korean office"}
                for i in range(n)]

    def test_hf_used_first_when_token_and_story(self):
        calls = {}
        old = (img_mod._hf_images, img_mod._free_ai_images)

        def fake_hf(scenes, img_dir, token, log=print, progress=None, should_stop=None,
                    indices=None, span=(0, 100), mode="", preset=""):
            calls["hf"] = token
            return {i: {"path": "/x/%d.jpg" % i, "source": "ai"} for i in range(len(scenes))}

        def fake_free(*a, **k):
            calls["free"] = True
            return {}

        img_mod._hf_images = fake_hf
        img_mod._free_ai_images = fake_free
        try:
            out = img_mod.build_image_plan(
                self._scenes(), {"title": "t"}, self.tmp, log=lambda *_: None,
                settings={"imageEngine": "free", "hfToken": "hf_tok", "mode": "story", "storyPreset": "issue"})
        finally:
            img_mod._hf_images, img_mod._free_ai_images = old
        self.assertEqual(calls.get("hf"), "hf_tok")
        self.assertNotIn("free", calls)
        self.assertEqual(len(out), 2)

    def test_free_pollinations_when_no_token(self):
        calls = {}
        old = (img_mod._hf_images, img_mod._free_ai_images)

        def fake_hf(*a, **k):
            calls["hf"] = True
            return {}

        def fake_free(scenes, *a, **k):
            calls["free"] = True
            return {i: {"path": "/y/%d.jpg" % i, "source": "ai"} for i in range(len(scenes))}

        img_mod._hf_images = fake_hf
        img_mod._free_ai_images = fake_free
        try:
            img_mod.build_image_plan(self._scenes(), {"title": "t"}, self.tmp,
                                     log=lambda *_: None,
                                     settings={"imageEngine": "free", "mode": "story", "storyPreset": "issue"})
        finally:
            img_mod._hf_images, img_mod._free_ai_images = old
        self.assertNotIn("hf", calls)
        self.assertTrue(calls.get("free"))

    def test_hf_failure_falls_back_to_free_ai(self):
        calls = {}
        old = (img_mod._hf_images, img_mod._free_ai_images)

        def fake_hf(*a, **k):
            raise img_mod.HFError("quota", fatal=True, status=402)

        def fake_free(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                      indices=None, span=(0, 100), gap=None, mode="", preset=""):
            calls["free"] = list(indices)
            return {i: {"path": "/z/%d.jpg" % i, "source": "ai"} for i in indices}

        img_mod._hf_images = fake_hf
        img_mod._free_ai_images = fake_free
        try:
            out = img_mod.build_image_plan(
                self._scenes(3), {"title": "t"}, self.tmp, log=lambda *_: None,
                settings={"imageEngine": "hf", "hfToken": "hf_tok", "mode": "story", "storyPreset": "issue"})
        finally:
            img_mod._hf_images, img_mod._free_ai_images = old
        self.assertEqual(calls.get("free"), [0, 1, 2])
        self.assertEqual(len(out), 3)

    def test_hf_prompt_has_webtoon_look_and_no_lettering(self):
        prompt = img_mod.scene_prompt({"keyword_ko": "아침", "imagePromptEn": "a tired Korean man"},
                                      0, "", mode="story", preset="issue", engine="hf")
        self.assertIn("webtoon", prompt.lower())
        self.assertIn("no lettering", prompt)
        self.assertIn("no signboards", prompt)
        self.assertIn("no wall posters", prompt)

    def test_stickman_mode_never_reaches_image_engines(self):
        """스틱맨은 빌드 단계에서 AI 그림 함수로 가지 않는다(서버 분기 확인)."""
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("if stick:", src)
        self.assertIn("stick_mod.build_image_plan(", src)


class SubtitleBurnChunkTest(unittest.TestCase):
    """자막이 많을 때(20줄 근처) ffmpeg 입력이 넘쳐 'Cannot allocate memory' 로 죽던 문제."""

    def setUp(self):
        from engine import video as video_mod
        self.v = video_mod
        self.tmp = tempfile.mkdtemp()
        self.cues = []
        for i in range(10):
            p = os.path.join(self.tmp, "c%02d.png" % i)
            with open(p, "wb") as f:
                f.write(b"\x89PNG\r\n")
            self.cues.append({"png": p, "start": i * 7.0, "end": i * 7.0 + 5.0})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_many_cues_are_burned_in_segments(self):
        calls = []
        old_run, old_dur = self.v.run, self.v._dur

        def fake_run(args, cwd=".", check=True, banner=None):
            calls.append(list(args))
            out = os.path.join(cwd, args[-1]) if cwd else args[-1]
            with open(out, "wb") as f:
                f.write(b"x")
            return 0

        self.v.run = fake_run
        self.v._dur = lambda f, p=None: 70.0
        try:
            got = self.v.burn_cues("ffmpeg", self.tmp, "src.mp4", self.cues, "subbed.mp4",
                                   log=lambda *_: None, ffprobe="ffprobe")
        finally:
            self.v.run, self.v._dur = old_run, old_dur
        burns = [c for c in calls if "-filter_complex" in c]
        concat = [c for c in calls if "concat" in c]
        self.assertEqual(got, "subbed.mp4")
        self.assertEqual(len(burns), 2)          # 10줄 → 8 + 2 두 구간
        self.assertEqual(len(concat), 1)         # 구간을 이어 붙인다
        self.assertEqual(sum(1 for c in burns[0] if c == "-threads"), 9)   # 입력마다 스레드 1 + 인코더
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "subbed.mp4")))

    def test_few_cues_one_pass(self):
        calls = []
        old_run, old_dur = self.v.run, self.v._dur

        def fake_run(args, cwd=".", check=True, banner=None):
            calls.append(list(args))
            with open(os.path.join(cwd, args[-1]), "wb") as f:
                f.write(b"x")
            return 0

        self.v.run = fake_run
        self.v._dur = lambda f, p=None: 20.0
        try:
            self.v.burn_cues("ffmpeg", self.tmp, "src.mp4", self.cues[:3], "one.mp4",
                             log=lambda *_: None, ffprobe="ffprobe")
        finally:
            self.v.run, self.v._dur = old_run, old_dur
        self.assertEqual(len([c for c in calls if "-filter_complex" in c]), 1)
        self.assertEqual(len([c for c in calls if "concat" in c]), 0)


class HuggingFaceVideoTest(unittest.TestCase):
    """Wan 2.2 Image-to-Video (앞 3장 훅) — 검증된 Gradio 스펙 고정."""

    def setUp(self):
        from engine import hfvideo as hv
        self.hv = hv
        self.tmp = tempfile.mkdtemp()
        self.img = os.path.join(self.tmp, "scene_001.jpg")
        with open(self.img, "wb") as f:
            f.write(_png_bytes())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_motion_data_matches_verified_spec(self):
        d = self.hv.motion_data("/tmp/gradio/x.jpg")
        self.assertEqual(len(d), 10)
        self.assertEqual(d[0], {"path": "/tmp/gradio/x.jpg",
                                "meta": {"_type": "gradio.FileData"}})
        self.assertEqual(d[2], 6)                       # steps 6 (잔상 방지)
        self.assertIn("ghosting", d[3])
        self.assertIn("static camera", d[1])
        self.assertIn("locked background", d[1])
        self.assertIn("no camera pan", d[1])
        self.assertEqual(d[4], 5.0)        # v2.3.11 — 반복(이음매)을 줄이려고 5초로

    def test_space_endpoint_and_paths(self):
        self.assertEqual(self.hv.HF_SPACE, "https://upsampler-wan-2-2-14b-image-to-video.hf.space")
        self.assertTrue(self.hv.UPLOAD_URL.endswith("/gradio_api/upload"))
        self.assertTrue(self.hv.CALL_URL.endswith("/gradio_api/call/generate_video"))

    def test_upload_multipart(self):
        body, ctype = self.hv.upload_payload(self.img)
        self.assertIn("multipart/form-data; boundary=", ctype)
        self.assertIn(b'name="files"', body)
        self.assertIn(b"scene_001.jpg", body)
        self.assertIn(b"Content-Type: image/jpeg", body)
        self.assertTrue(body.rstrip().endswith(b"--"))

    def test_upload_returns_server_path_with_auth(self):
        seen = {}

        def fake(req, timeout=0):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            return _Resp(json.dumps(["/tmp/gradio/abc/scene_001.jpg"]).encode())

        old = self.hv.urllib.request.urlopen
        self.hv.urllib.request.urlopen = fake
        try:
            got = self.hv.upload_image(self.img, "hf_tok")
        finally:
            self.hv.urllib.request.urlopen = old
        self.assertEqual(got, "/tmp/gradio/abc/scene_001.jpg")
        self.assertTrue(seen["url"].endswith("/gradio_api/upload"))
        self.assertEqual(seen["auth"], "Bearer hf_tok")

    def test_submit_posts_motion_prompt(self):
        seen = {}

        def fake(req, timeout=0):
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp(json.dumps({"event_id": "ev9"}).encode())

        old = self.hv.urllib.request.urlopen
        self.hv.urllib.request.urlopen = fake
        try:
            ev = self.hv.submit("/tmp/gradio/x.jpg", "hf_tok")
        finally:
            self.hv.urllib.request.urlopen = old
        self.assertEqual(ev, "ev9")
        self.assertEqual(seen["url"], self.hv.CALL_URL)
        data = seen["body"]["data"]
        self.assertEqual(data[2], 6)
        self.assertIn("static camera", data[1])

    def test_wait_reads_sse_video_url(self):
        lines = ["event: generating", "data: null",
                 "event: complete", "data: [{\"url\": \"https://space/file=clip.mp4\"}]"]

        old = self.hv.urllib.request.urlopen
        self.hv.urllib.request.urlopen = lambda *a, **k: _Resp(b"", {}, lines)
        try:
            url = self.hv.wait("ev9", "hf_tok")
        finally:
            self.hv.urllib.request.urlopen = old
        self.assertEqual(url, "https://space/file=clip.mp4")

    def test_wait_error_event_raises(self):
        old = self.hv.urllib.request.urlopen
        self.hv.urllib.request.urlopen = lambda *a, **k: _Resp(
            b"", {}, ["event: error", "data: You have exceeded your GPU quota"])
        try:
            with self.assertRaises(self.hv.HFVideoError) as ctx:
                self.hv.wait("e", "t")
        finally:
            self.hv.urllib.request.urlopen = old
        self.assertTrue(ctx.exception.fatal)

    def test_make_clip_round_trip(self):
        glue = b"\x00" * 8000

        def fake(req, timeout=0):
            url = req.full_url
            if url.endswith("/gradio_api/upload"):
                return _Resp(json.dumps(["/tmp/gradio/a.jpg"]).encode())
            if url.endswith("/gradio_api/call/generate_video"):
                return _Resp(json.dumps({"event_id": "e1"}).encode())
            if "/call/generate_video/e1" in url:
                return _Resp(b"", {}, ["event: complete",
                                       "data: [{\"url\": \"https://s/file=v.mp4\"}]"])
            return _Resp(glue, {"Content-Type": "video/mp4"})

        old = self.hv.urllib.request.urlopen
        self.hv.urllib.request.urlopen = fake
        try:
            out = self.hv.make_clip(self.img, os.path.join(self.tmp, "c.mp4"), "hf_tok")
        finally:
            self.hv.urllib.request.urlopen = old
        self.assertTrue(os.path.isfile(out))
        self.assertGreater(os.path.getsize(out), 5000)

    def test_make_clips_only_first_three_and_failure_falls_back(self):
        imgs = [{"path": self.img} for _ in range(5)]
        calls = []
        old = self.hv.make_clip

        def fake_clip(path, dest, token, prompt=None, **kw):
            calls.append(dest)
            if len(calls) == 2:
                raise self.hv.HFVideoError("space busy")
            with open(dest, "wb") as f:
                f.write(b"\x00" * 6000)
            return dest

        self.hv.make_clip = fake_clip
        try:
            got = self.hv.make_clips(imgs, self.tmp, "hf_tok", max_scenes=3,
                                     log=lambda *_: None)
        finally:
            self.hv.make_clip = old
        self.assertEqual(len(calls), 3)               # 4·5장은 부르지 않는다
        self.assertEqual(sorted(got.keys()), [0, 2])  # 실패한 2장은 정지 이미지로
        for p in got.values():
            self.assertTrue(os.path.isfile(p))

    def test_no_token_returns_empty(self):
        self.assertEqual(self.hv.make_clips([{"path": self.img}], self.tmp, "",
                                            log=lambda *_: None), {})

    def test_fatal_error_stops_attempts(self):
        calls = {"n": 0}
        old = self.hv.make_clip

        def fatal(*a, **k):
            calls["n"] += 1
            raise self.hv.HFVideoError("토큰 권한 없음", fatal=True, status=401)

        self.hv.make_clip = fatal
        try:
            got = self.hv.make_clips([{"path": self.img} for _ in range(3)], self.tmp,
                                     "hf_tok", log=lambda *_: None)
        finally:
            self.hv.make_clip = old
        self.assertEqual(got, {})
        self.assertEqual(calls["n"], 1)

    def test_server_wires_motion_to_first_scenes(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("hfvideo_mod.make_clips(", src)
        self.assertIn("max_scenes=3", src)
        self.assertIn('"video": clip', src)


if __name__ == "__main__":
    unittest.main()
