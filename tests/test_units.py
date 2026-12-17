# -*- coding: utf-8 -*-
"""단위 테스트 — python -m unittest discover -s tests"""
import datetime
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto, cost, eleven, images, jsonfix, media, music, script, sources, thumbnail, util, video  # noqa: E402
from engine import youtube_upload as yt  # noqa: E402


def load_server(name="srv_unit"):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


srv = load_server()


class JsonRepairTest(unittest.TestCase):
    """v2.2.3 — Gemini가 흘린 따옴표·줄바꿈·쉼표를 살려서 해석한다."""

    def test_plain_json_untouched(self):
        d = {"title": "정상", "scenes": [{"h": 1}]}
        self.assertEqual(jsonfix.loads_loose(json.dumps(d, ensure_ascii=False)), d)

    def test_unescaped_quotes_inside_string(self):
        bad = '{"title": "박경리 토지 숨은 비극", "hook": "왜 "토지"였을까", "n": 1}'
        d = jsonfix.loads_loose(bad)
        self.assertEqual(d["title"], "박경리 토지 숨은 비극")
        self.assertEqual(d["hook"], '왜 "토지"였을까')
        self.assertEqual(d["n"], 1)

    def test_code_fence_and_trailing_comma(self):
        txt = '```json\n{"title": "a", "scenes": [{"h": 1},],}\n```'
        self.assertEqual(jsonfix.loads_loose(txt), {"title": "a", "scenes": [{"h": 1}]})

    def test_raw_newline_and_tab_inside_string(self):
        d = jsonfix.loads_loose('{"t": "첫 줄\n둘째 줄", "u": "탭\t들어감"}')
        self.assertEqual(d["t"], "첫 줄\n둘째 줄")
        self.assertEqual(d["u"], "탭\t들어감")

    def test_single_quotes_and_python_literals(self):
        d = jsonfix.loads_loose("{'title': '토지', 'ok': True, 'n': None}")
        self.assertEqual(d, {"title": "토지", "ok": True, "n": None})

    def test_truncated_json_is_closed(self):
        d = jsonfix.loads_loose('{"title": "a", "scenes": [{"h": "a"}, {"h": "b"}')
        self.assertEqual(d["title"], "a")
        self.assertEqual([s["h"] for s in d["scenes"]], ["a", "b"])

    def test_explanation_around_json(self):
        d = jsonfix.loads_loose('설명입니다.\n```json\n{"a": 1}\n```\n끝.')
        self.assertEqual(d, {"a": 1})

    def test_doubled_closing_quote(self):
        """이스케이프가 빠져 닫는 따옴표가 겹친 경우("..."")도 글자를 잃지 않는다."""
        src = '{"heading": "최참판댁 "안방"", "keyword_ko": "박경리", "u": "Park "Kyongni""}'
        d = jsonfix.loads_loose(src)
        self.assertEqual(d["heading"], '최참판댁 "안방"')
        self.assertEqual(d["keyword_ko"], "박경리")
        self.assertEqual(d["u"], 'Park "Kyongni"')

    def test_hard_garbage_raises(self):
        for bad in ("", "이건 JSON이 아닙니다", "{완전 깨짐"):
            with self.assertRaises(ValueError):
                jsonfix.loads_loose(bad)
        self.assertEqual(jsonfix.loads_or("깨짐", {"d": 1}), {"d": 1})

    def test_script_extract_json_uses_repair(self):
        bad = '{"title": "a", "hook": "그는 "안녕"이라고", "scenes": []}'
        self.assertEqual(script._extract_json(bad)["title"], "a")


class PlanJsonRetryTest(unittest.TestCase):
    """깨진 설계도 JSON — 복구 → 재요청(형식 지시) → 줄글 설계도 순서로 이어진다."""

    class G:
        def __init__(self, replies):
            self.replies = list(replies)
            self.prompts = []

        def generate(self, prompt, **kw):
            self.prompts.append(prompt)
            return self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]

    GOOD = json.dumps({"title": "토지의 밤", "hook": "왜", "scenes": [
        {"heading": "장면 %d" % i, "keyword_ko": "검색어%d" % i, "keyword_en": "kw %d" % i,
         "imagePromptEn": "a scene %d" % i} for i in range(3)]}, ensure_ascii=False)

    def test_repair_avoids_second_call(self):
        broken = self.GOOD.replace('"hook": "왜"', '"hook": "왜 "그때"였나"')
        g = self.G([broken])
        plan = script.plan_scenes(g, "자료", "박경리 토지", 5, 3, log=lambda *_: None)
        self.assertEqual(len(g.prompts), 1, "복구되면 다시 묻지 않는다")
        self.assertEqual(len(plan["scenes"]), 3)

    def test_retry_with_strict_instruction(self):
        g = self.G(["이건 JSON이 아닙니다", self.GOOD])
        plan = script.plan_scenes(g, "자료", "주제", 5, 3, log=lambda *_: None)
        self.assertEqual(len(g.prompts), 2)
        self.assertIn("순수 JSON", g.prompts[1])
        self.assertIn("작은따옴표", g.prompts[1])
        self.assertEqual(len(plan["scenes"]), 3)

    def test_line_fallback_when_json_never_works(self):
        lines = "\n".join("%d. 장면 %d | 검색어%d | english %d" % (i + 1, i + 1, i + 1, i + 1)
                          for i in range(3))
        g = self.G(["JSON 아님", "JSON 아님", "JSON 아님", lines])
        plan = script.plan_scenes(g, "자료", "주제", 5, 3, log=lambda *_: None)
        self.assertEqual(len(g.prompts), 4, "JSON 3회 + 줄글 1회")
        self.assertIn("줄글", g.prompts[3])
        self.assertEqual([s["heading"] for s in plan["scenes"]], ["장면 1", "장면 2", "장면 3"])
        self.assertEqual(plan["scenes"][0]["keyword_en"], "english 1")


class ParseTest(unittest.TestCase):
    def test_markers(self):
        txt = "[장면: 경주 천마총 | Gyeongju Cheonmachong]\n첫 문장입니다. 두 번째 문장.\n\n[장면: 로마 유리 | Roman glass]\n다음 장면 문장입니다."
        got = script.parse_script(txt)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["keyword_ko"], "경주 천마총")
        self.assertEqual(got[0]["keyword_en"], "Gyeongju Cheonmachong")
        self.assertIn("첫 문장", got[0]["text"])

    def test_no_marker(self):
        self.assertEqual(script.parse_script("그냥 문장"), [])

    def test_clean(self):
        t = script._clean_narration("**굵게** (지문) 텍스트")
        self.assertNotIn("**", t)
        self.assertNotIn("지문", t)


class PromptTest(unittest.TestCase):
    class G:
        prompt = ""

        def generate(self, prompt, **kw):
            self.prompt = prompt
            return json.dumps({"title": "t", "hook": "h", "scenes": [
                {"heading": "a", "keyword_ko": "k", "keyword_en": "e",
                 "shot": "wide establishing", "imagePromptEn": "a castle at dawn"}] * 3}, ensure_ascii=False)

    def test_percent_in_facts(self):
        g = self.G()
        plan = script.plan_scenes(g, "성장률은 20%였고 7%가 줄었다", "kw", 5, 3)
        self.assertIn("20%", g.prompt)
        self.assertNotIn("%%", g.prompt)
        self.assertEqual(plan["scenes"][0]["imagePromptEn"], "a castle at dawn")
        self.assertEqual(plan["scenes"][0]["shot"], "wide establishing")

    def test_scene_prompt_style(self):
        p = images.scene_prompt({"imagePromptEn": "a Joseon market at night", "shot": "medium shot"})
        self.assertIn("a Joseon market at night", p)
        # v2.3.16 — 기본 화풍은 실사 시네마틱(영화 스틸). 옛 일러스트 문구도 화풍 설정에 따라 쓸 수 있다.
        self.assertTrue("cinematic high-definition historical documentary still" in p
                        or "modern high-definition historical documentary illustration" in p, p[:160])
        self.assertIn("no cartoon", p)
        self.assertIn("medium shot", p)
        # 영문 프롬프트가 비어도 검색어로 대체
        p2 = images.scene_prompt({"keyword_en": "Roman glass"}, 1)
        self.assertIn("Roman glass", p2)


class BudgetTest(unittest.TestCase):
    def test_budget(self):
        n5, per5 = srv._budget(5)
        n30, per30 = srv._budget(30)
        self.assertTrue(20 <= n5 <= 30, n5)
        self.assertTrue(130 <= n30 <= 170, n30)
        self.assertTrue(35 <= per5 <= 80, per5)
        # v2.3.17 — 성우 속도는 실측 초당 5.2자(ko-KR-InJoonNeural -8% · 0.36초 쉼)
        est5 = n5 * per5 / 5.2
        self.assertLess(abs(est5 - 300) / 300, 0.12, est5)
        # 장면 전환 속도(18/12/8초) 유지
        self.assertEqual(srv._budget(5, 18)[0], 17)
        self.assertEqual(srv._budget(5, 8)[0], 38)


class UtilTest(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(util.safe_name('a/b:c*?"<>|'), "a b c")
        self.assertTrue(len(util.safe_name("가" * 200)) <= 60)

    def test_mask(self):
        self.assertTrue(util.mask_key("AIzaSyABCDEFGHIJKLMN").endswith("LMN"))

    def test_settings_defaults(self):
        s = util.load_settings()
        for k in ("geminiKeys", "paidGeminiKey", "imageEngine", "voiceEngine", "elevenKey",
                  "elevenVoiceId", "elevenModel", "imageFallback", "veoOpening"):
            self.assertIn(k, s)
        self.assertIn(s["imageEngine"], ("free", "nano3", "flash"))


class CostTest(unittest.TestCase):
    def test_free_is_zero(self):
        e = cost.estimate(5, "free", False, "free")
        self.assertEqual(e["total"], 0)
        self.assertEqual(e["scenes"], 25)
        self.assertEqual(cost.scenes_for(5, 18), 17)
        self.assertEqual(cost.scenes_for(5, 8), 38)

    def test_nano_and_opening(self):
        e = cost.estimate(5, "nano3", True, "elevenlabs")
        parts = {p["key"]: p for p in e["parts"]}
        self.assertEqual(parts["image"]["won"], cost.won(0.0504 * 25))
        self.assertEqual(parts["video"]["won"], cost.won(0.104 * 21))
        self.assertGreater(parts["voice"]["won"], 0)
        self.assertEqual(e["total"], sum(p["won"] for p in e["parts"]))
        self.assertIn("원", cost.describe(e))


class MediaTest(unittest.TestCase):
    def test_extract_media(self):
        resp = {"steps": [{"type": "thought", "content": [{"type": "text", "text": "x"}]},
                          {"type": "model_output",
                           "content": [{"type": "image", "data": "QUJD"}]}]}
        self.assertEqual(media._media_b64(resp, "image"), "QUJD")
        self.assertIsNone(media._media_b64(resp, "video"))

    def test_friendly(self):
        self.assertIn("유료 Gemini API 키", media._friendly(
            400, '{"error":{"message":"API key not valid. Please pass a valid API key."}}'))
        self.assertIn("한도", media._friendly(429, '{"error":{"message":"Quota exceeded"}}'))
        self.assertIn("결제", media._friendly(403, '{"error":{"message":"Billing disabled"}}'))

    def test_fit_aspect(self):
        from PIL import Image
        im = Image.new("RGB", (1600, 1000))
        out = media._fit_aspect(im, 1440, 2560)
        self.assertEqual(out.size, (1440, 2560))
        out2 = media._fit_aspect(im, 2560, 1440)
        self.assertEqual(out2.size, (2560, 1440))

    def test_no_key(self):
        with self.assertRaises(media.MediaError):
            media.generate_image("x", "/tmp/x.jpg", "")


class ElevenTest(unittest.TestCase):
    def test_friendly(self):
        self.assertIn("API 키", eleven._friendly(401, '{"detail":{"message":"Invalid API key"}}'))
        self.assertIn("한도", eleven._friendly(429, '{"detail":{"message":"quota"}}'))

    def test_no_key(self):
        with self.assertRaises(eleven.ElevenError):
            eleven.tts("hi", "/tmp/x.mp3", "", "voice")


class SourcesTest(unittest.TestCase):
    def test_split_url(self):
        a = sources.split_input("https://namu.wiki/w/%EC%B2%A8%EC%84%B1%EB%8C%80")
        self.assertEqual(a["kind"], "namu")
        self.assertEqual(a["value"], "첨성대")
        b = sources.split_input("https://ko.wikipedia.org/wiki/천마총")
        self.assertEqual(b["kind"], "wiki")
        self.assertEqual(b["lang"], "ko")
        c = sources.split_input("경주 로마 유리잔")
        self.assertEqual(c["kind"], "keyword")


class ThumbTest(unittest.TestCase):
    def test_make(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "a.jpg")
            Image.new("RGB", (2000, 1400), (90, 70, 40)).save(src)
            out = os.path.join(td, "t.png")
            thumbnail.make_thumbnail(src, out, ["로마 유리잔", "신라의 비밀"])
            with Image.open(out) as im:
                self.assertEqual(im.size, (1280, 720))
            self.assertGreater(os.path.getsize(out), 20000)

    def test_vertical(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "a.jpg")
            Image.new("RGB", (1400, 2000), (90, 70, 40)).save(src)
            out = os.path.join(td, "t.png")
            thumbnail.make_thumbnail(src, out, ["그날의 마음"], w=1080, h=1920,
                                     accent=(255, 196, 120), default_text="그날의 마음")
            with Image.open(out) as im:
                self.assertEqual(im.size, (1080, 1920))


class MusicTest(unittest.TestCase):
    def _check(self, style):
        import wave
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "bgm.wav")
            music.make_bgm(p, 8, style=style)
            self.assertTrue(os.path.getsize(p) > 500000)
            with wave.open(p) as w:
                self.assertEqual(w.getnchannels(), 2)
                self.assertAlmostEqual(w.getnframes() / w.getframerate(), 8, delta=0.2)

    def test_bgm_doc(self):
        self._check("doc")



class VideoSpecTest(unittest.TestCase):
    def test_spec(self):
        self.assertEqual((video.W, video.H, video.SW, video.SH), (1920, 1080, 2048, 1152))
        self.assertAlmostEqual(video.XFADE, 0.8)

    def test_grade(self):
        # v2.3.6 — 비네트·채도 감소·음수 밝기(어둡고 올드한 화면의 원인)를 뺐다.
        self.assertNotIn("vignette", video.GRADE)
        self.assertIn("saturation=1.10", video.GRADE)
        self.assertIn("brightness=0.025", video.GRADE)

    def test_filter_strings(self):
        f = video._image_filter(0, 100, 4.0, video.W, video.H, video.SW, video.SH, video.GRADE)
        self.assertIn("zoompan", f)
        self.assertIn("s=1920x1080", f)
        self.assertNotIn("vignette", f)
        v = video._video_filter(0, 4.0, video.W, video.H, video.SW, video.SH, video.GRADE)
        self.assertNotIn("zoompan", v)
        self.assertIn("trim=duration=4.000", v)
        self.assertIn("scale=1920:1080", v)


class FfmpegTest(unittest.TestCase):
    def test_find(self):
        ff, fp = util.find_ffmpeg()
        self.assertTrue(os.path.isfile(ff))
        self.assertGreaterEqual(util.ffmpeg_version(ff)[0], 4)


# ================================================================== v2.1
NOW = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=auto.KST)


class AutoPlanTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(auto.clamp_count(3), 3)
        self.assertEqual(auto.clamp_count(5), 5)
        self.assertEqual(auto.clamp_count(7), 1)
        self.assertEqual(auto.clamp_count("x"), 1)
        self.assertEqual(auto.clamp_action("scheduled"), "scheduled")
        self.assertEqual(auto.clamp_action("nope"), "local")
        self.assertEqual(auto.clamp_interval(2), 2)
        self.assertEqual(auto.clamp_interval(9), 1)
        self.assertEqual(auto.clamp_hour(25), 10)

    def test_local_plan_has_no_slots(self):
        p = auto.plan_batch(3, "local")
        self.assertEqual(p["count"], 3)
        self.assertEqual(p["slots"], ["", "", ""])
        self.assertEqual(p["action"], "local")

    def test_schedule_slots_interval(self):
        s = auto.schedule_slots(3, "2026-12-20", 2, 10, now=NOW)
        self.assertEqual(s, ["2026-12-20T10:00:00+09:00", "2026-12-22T10:00:00+09:00",
                             "2026-12-24T10:00:00+09:00"])
        daily = auto.schedule_slots(3, "2026-12-20", 1, 10, now=NOW)
        self.assertEqual([x[8:10] for x in daily], ["20", "21", "22"])

    def test_past_start_is_pushed_forward(self):
        # 오늘 10시는 이미 지난 시각(현재 12시) → 내일부터
        s = auto.schedule_slots(3, "2026-12-11", 1, 10, now=NOW)
        self.assertEqual(s, ["2026-12-12T10:00:00+09:00", "2026-12-13T10:00:00+09:00",
                             "2026-12-14T10:00:00+09:00"])
        # 간격이 3일이면 중복 없이 3일씩
        s3 = auto.schedule_slots(3, "2026-12-11", 3, 10, now=NOW)
        self.assertEqual(len(set(s3)), 3)
        self.assertEqual([x[:10] for x in s3], ["2026-12-14", "2026-12-17", "2026-12-20"])

    def test_default_start_is_tomorrow(self):
        s = auto.schedule_slots(1, None, 1, 10, now=NOW)
        self.assertTrue(s[0].startswith("2026-12-12"))

    def test_parse_date_formats(self):
        self.assertEqual(auto.parse_date("2026-12-20"), datetime.date(2026, 12, 20))
        self.assertEqual(auto.parse_date("2026.12.20"), datetime.date(2026, 12, 20))
        self.assertEqual(auto.parse_date("2026년 12월 20일"), datetime.date(2026, 12, 20))
        self.assertEqual(auto.parse_date("", today=NOW.date()), datetime.date(2026, 12, 12))


class TopicPickTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(auto.normalize_title("경주 신라 로마 유리잔"),
                         auto.normalize_title("경주신라로마유리잔! "))

    def test_dedupe_and_exclude(self):
        items = [{"title": "경주 신라 로마 유리잔", "hook": "a"},
                 {"title": "경주신라로마유리잔", "hook": "b"},
                 {"title": "정복자 티무르", "hook": "c"}]
        got = auto.dedupe_titles(items, exclude=["정복자 티무르"])
        self.assertEqual([g["title"] for g in got], ["경주 신라 로마 유리잔"])

    def test_pick_topics_avoids_history(self):
        excl = [t["title"] for t in script.CURATED_TOPICS[:6]]
        got = auto.pick_topics(3, exclude=excl, keys=[], log=lambda *_: None)
        self.assertEqual(len(got), 3)
        keys = {auto.normalize_title(g["title"]) for g in got}
        self.assertEqual(len(keys), 3, "이번 묶음 안에서도 중복이 없어야 한다")
        for e in excl:
            self.assertNotIn(auto.normalize_title(e), keys)
        for g in got:
            self.assertTrue(g["title"])

    def test_pick_topics_fills_beyond_curated(self):
        got = auto.pick_topics(3, exclude=[t["title"] for t in script.CURATED_TOPICS],
                               keys=[], log=lambda *_: None)
        self.assertEqual(len(got), 3)
        self.assertTrue(all(g["title"] for g in got))


class UploadMetaTest(unittest.TestCase):
    RESULT = {"titles": ["천 년 전 하늘을 읽은 사람들", "둘째 안"], "title": "가제",
              "description": "경주 한복판 9미터 돌탑.", "hashtags": ["#역사", "#신라"],
              "tags": ["첨성대", "신라 천문", "역사 다큐"],
              "folder": "/tmp/ep", "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
              "thumbnail": "썸네일.png"}

    def test_payload(self):
        p = auto.upload_payload(self.RESULT)
        self.assertEqual(p["title"], "천 년 전 하늘을 읽은 사람들")
        self.assertIn("AI로 재현한", p["description"])
        self.assertIn("#역사", p["description"])
        self.assertIn("첨성대", p["tags"])
        self.assertIn("역사", p["tags"])          # 해시태그가 태그로도
        self.assertEqual(p["video_path"], os.path.join("/tmp/ep", "본편.mp4"))
        self.assertIn("#Shorts", p["shorts_title"])

    def test_notice_not_duplicated(self):
        r = dict(self.RESULT, description="설명\n\n" + auto.AI_NOTICE)
        p = auto.upload_payload(r)
        self.assertEqual(p["description"].count("AI로 재현한"), 1)

    def test_long_title_and_tags(self):
        r = dict(self.RESULT, titles=["가" * 200], tags=["태그%d" % i for i in range(60)])
        p = auto.upload_payload(r)
        self.assertLessEqual(len(p["title"]), 100)
        self.assertLessEqual(sum(len(t) + 1 for t in p["tags"]), 460)

    def test_shorts_description(self):
        d = auto.shorts_description(auto.upload_payload(self.RESULT), "https://youtu.be/ABC")
        self.assertIn("https://youtu.be/ABC", d)
        self.assertIn("#Shorts", d)
        self.assertIn("AI로 재현한", d)

    def test_upload_episode_local_skips(self):
        calls = []
        up = auto.upload_episode(self.RESULT, "local", uploader=lambda *a, **k: calls.append(a))
        self.assertEqual(up["status"], "skipped")
        self.assertEqual(calls, [])

    def test_upload_episode_calls_main_and_shorts(self):
        sent = []

        def fake(path, title, desc, tags=None, privacy="unlisted", publish_at=None,
                 thumbnail_path="", log=print, token=None):
            sent.append({"path": path, "title": title, "desc": desc, "privacy": privacy,
                         "publish_at": publish_at, "thumb": thumbnail_path})
            return {"videoId": "id%d" % len(sent), "url": "https://youtu.be/id%d" % len(sent),
                    "privacy": privacy, "publishAt": publish_at or "",
                    "thumbnail": bool(thumbnail_path)}

        with tempfile.TemporaryDirectory() as td:
            for n in ("본편.mp4", "쇼츠_예고편.mp4", "썸네일.png"):
                open(os.path.join(td, n), "wb").write(b"x")
            r = dict(self.RESULT, folder=td)
            up = auto.upload_episode(
                r, "scheduled", "2026-12-20T10:00:00+09:00", uploader=fake)
        self.assertEqual(up["status"], "done")
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0]["publish_at"], "2026-12-20T10:00:00+09:00")
        self.assertEqual(sent[0]["privacy"], "private")
        self.assertTrue(sent[0]["thumb"].endswith("썸네일.png"))
        self.assertIn("https://youtu.be/id1", sent[1]["desc"])
        self.assertIn("#Shorts", sent[1]["title"])
        self.assertEqual(up["shorts"]["url"], "https://youtu.be/id2")


class YouTubeClientTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self._base = util.BASE
        util.BASE = self.td
        self._http = yt._http

    def tearDown(self):
        util.BASE = self._base
        yt._http = self._http
        shutil.rmtree(self.td, ignore_errors=True)

    def test_normalize_installed(self):
        c = yt.normalize_client({"installed": {"client_id": "a.apps.googleusercontent.com",
                                                "client_secret": "s", "project_id": "p"}})
        self.assertEqual(c["type"], "installed")
        self.assertEqual(c["project_id"], "p")

    def test_normalize_web_and_flat(self):
        c = yt.normalize_client(json.dumps({"web": {"client_id": "b.apps.googleusercontent.com",
                                                     "client_secret": "s"}}))
        self.assertEqual(c["type"], "web")
        c2 = yt.normalize_client({"client_id": "c.apps.googleusercontent.com", "client_secret": "s"})
        self.assertEqual(c2["client_id"], "c.apps.googleusercontent.com")

    def test_normalize_rejects(self):
        for bad in ("not json", {}, {"installed": {"client_id": "x", "client_secret": "s"}},
                    {"installed": {"client_id": "a.apps.googleusercontent.com"}}):
            with self.assertRaises(yt.YouTubeError):
                yt.normalize_client(bad)

    def test_save_and_status(self):
        yt.save_client({"installed": {"client_id": "a.apps.googleusercontent.com", "client_secret": "s"}})
        self.assertTrue(os.path.isfile(yt.client_path()))
        st = yt.status()
        self.assertTrue(st["clientReady"])
        self.assertFalse(st["connected"])
        self.assertIn("…", st["clientIdMasked"])
        self.assertFalse(yt.is_connected())

    def test_refresh_when_expired(self):
        yt.save_client({"installed": {"client_id": "a.apps.googleusercontent.com", "client_secret": "s"}})
        yt.save_token({"access_token": "OLD", "refresh_token": "RT", "expires_at": time.time() - 10})
        seen = {}

        def fake(method, url, data=None, headers=None, timeout=120):
            seen["body"] = (data or b"").decode()
            return 200, {}, json.dumps({"access_token": "NEW", "expires_in": 3600}).encode()

        yt._http = fake
        self.assertEqual(yt.access_token(), "NEW")
        self.assertIn("grant_type=refresh_token", seen["body"])
        self.assertEqual(yt.load_token()["access_token"], "NEW")
        # 아직 유효하면 네트워크 호출 없이 그대로
        yt._http = lambda *a, **k: (_ for _ in ()).throw(AssertionError("불려서는 안 됨"))
        self.assertEqual(yt.access_token(), "NEW")

    def test_not_connected_raises(self):
        yt.save_client({"installed": {"client_id": "a.apps.googleusercontent.com", "client_secret": "s"}})
        with self.assertRaises(yt.YouTubeError):
            yt.access_token()

    def test_pkce_and_auth_url(self):
        v, ch = yt._pkce_pair()
        self.assertGreaterEqual(len(v), 43)
        self.assertNotIn("=", ch)
        c = {"client_id": "a.apps.googleusercontent.com", "client_secret": "s"}
        u = yt.auth_url(c, "http://127.0.0.1:8123/oauth2callback", "ST", ch)
        self.assertIn("code_challenge_method=S256", u)
        self.assertIn("access_type=offline", u)
        self.assertIn("youtube.upload", u)
        self.assertIn("state=ST", u)

    def test_video_body(self):
        b = yt.build_video_body("제목", "설명", ["a", "b"], privacy="public",
                                publish_at="2026-12-20T10:00:00+09:00")
        self.assertEqual(b["status"]["privacyStatus"], "private")
        self.assertEqual(b["status"]["publishAt"], "2026-12-20T10:00:00+09:00")
        self.assertEqual(b["snippet"]["categoryId"], "27")
        self.assertFalse(b["status"]["selfDeclaredMadeForKids"])
        self.assertLessEqual(len(yt.build_video_body("가" * 300, "")["snippet"]["title"]), 100)

    def test_error_messages(self):
        q = yt._api_error(403, b'{"error":{"message":"Quota exceeded","errors":[{"reason":"quotaExceeded"}]}}')
        self.assertIn("한도", q)
        self.assertIn("다시 연결", yt._api_error(401, b"{}"))
        self.assertIn("채널 전화번호", yt._api_error(403, b'{"error":{"message":"The user is not enabled for custom thumbnails"}}'))
        self.assertIn("서버", yt._api_error(503, b"{}"))


class YouTubeUploadTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self._base = util.BASE
        self._http = yt._http
        self._chunk = yt.CHUNK
        util.BASE = self.td
        yt.save_client({"installed": {"client_id": "a.apps.googleusercontent.com", "client_secret": "s"}})
        yt.save_token({"access_token": "AT", "refresh_token": "RT", "expires_at": time.time() + 9999})
        self.calls = []

    def tearDown(self):
        util.BASE = self._base
        yt._http = self._http
        yt.CHUNK = self._chunk
        shutil.rmtree(self.td, ignore_errors=True)

    def _fake(self, statuses=None, video=None, thumb_status=200):
        statuses = list(statuses or [])
        video = video or {"id": "VID1", "snippet": {"title": "t"},
                          "status": {"privacyStatus": "unlisted"}}

        def fake(method, url, data=None, headers=None, timeout=120):
            headers = {str(k).lower(): v for k, v in (headers or {}).items()}
            self.calls.append({"method": method, "url": url, "range": headers.get("content-range"),
                               "len": len(data or b""), "body": data})
            if "uploadType=resumable" in url:
                return 200, {"location": "https://up.example/s1"}, b"{}"
            if url.startswith("https://up.example/s1"):
                st = statuses.pop(0) if statuses else 200
                if st == 308:
                    return 308, {"range": "bytes=0-%d" % (len(data or b"") - 1)}, b""
                return st, {}, json.dumps(video).encode()
            if "thumbnails/set" in url:
                return thumb_status, {}, b'{"items":[]}'
            return 404, {}, b'{"error":{"message":"nope"}}'
        yt._http = fake

    def test_upload_main_with_thumbnail(self):
        self._fake()
        p = os.path.join(self.td, "v.mp4")
        open(p, "wb").write(b"x" * 32)
        t = os.path.join(self.td, "t.png")
        open(t, "wb").write(b"png")
        r = yt.upload_video(p, "제목", "설명", tags=["역사"], privacy="unlisted",
                            thumbnail_path=t, log=lambda *_: None)
        self.assertEqual(r["videoId"], "VID1")
        self.assertEqual(r["url"], "https://youtu.be/VID1")
        self.assertTrue(r["thumbnail"])
        self.assertEqual([c["method"] for c in self.calls], ["POST", "PUT", "POST"])
        self.assertEqual(self.calls[1]["range"], "bytes 0-31/32")
        self.assertIn("thumbnails/set", self.calls[2]["url"])

    def test_multi_chunk_and_308(self):
        yt.CHUNK = 16
        self._fake(statuses=[308])          # 첫 청크는 308 → 다음으로
        p = os.path.join(self.td, "v.mp4")
        open(p, "wb").write(b"y" * 32)
        r = yt.upload_video(p, "제목", "설명", log=lambda *_: None)
        self.assertEqual(r["videoId"], "VID1")
        puts = [c for c in self.calls if c["method"] == "PUT"]
        self.assertEqual(len(puts), 2)
        self.assertEqual(puts[0]["range"], "bytes 0-15/32")
        self.assertEqual(puts[1]["range"], "bytes 16-31/32")

    def test_thumbnail_failure_is_not_fatal(self):
        self._fake(thumb_status=403)
        p = os.path.join(self.td, "v.mp4")
        open(p, "wb").write(b"z" * 8)
        t = os.path.join(self.td, "t.png")
        open(t, "wb").write(b"png")
        logs = []
        r = yt.upload_video(p, "제목", "설명", thumbnail_path=t, log=logs.append)
        self.assertEqual(r["videoId"], "VID1")
        self.assertFalse(r["thumbnail"])
        self.assertTrue(any("썸네일" in x for x in logs))

    def test_upload_error_raises(self):
        self._fake(statuses=[400])
        p = os.path.join(self.td, "v.mp4")
        open(p, "wb").write(b"z" * 8)
        with self.assertRaises(yt.YouTubeError):
            yt.upload_video(p, "제목", "설명", log=lambda *_: None)

    def test_missing_file(self):
        with self.assertRaises(yt.YouTubeError):
            yt.upload_video(os.path.join(self.td, "none.mp4"), "t", "d")

    def test_disconnect_clears_token(self):
        self._fake()
        yt.disconnect(log=lambda *_: None)
        self.assertFalse(yt.is_connected())
        self.assertFalse(os.path.isfile(yt.token_path()))


class OAuthFlowTest(unittest.TestCase):
    """로컬 콜백(127.0.0.1) + PKCE 교환까지 실제로 돌려 본다."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self._base = util.BASE
        self._http = yt._http
        util.BASE = self.td
        yt.save_client({"installed": {"client_id": "a.apps.googleusercontent.com",
                                      "client_secret": "s"}})
        self.seen = {}

        def fake(method, url, data=None, headers=None, timeout=120):
            if "oauth2.googleapis.com/token" in url:
                self.seen["body"] = (data or b"").decode()
            if "channels?" in url:
                return 200, {}, json.dumps({"items": [{"id": "UC9", "snippet": {"title": "테스트 채널"},
                                                       "statistics": {"subscriberCount": "3"}}]}).encode()
            return 200, {}, json.dumps({"access_token": "AT", "refresh_token": "RT",
                                        "expires_in": 3600}).encode()
        yt._http = fake

    def tearDown(self):
        util.BASE = self._base
        yt._http = self._http
        yt._FLOWS.clear()
        shutil.rmtree(self.td, ignore_errors=True)

    def test_callback_completes_connection(self):
        client = yt.load_client()
        flow = yt.LoopbackFlow(client, log=lambda *_: None)
        flow.serve()
        try:
            url = flow.url()
            self.assertIn("redirect_uri=http%3A%2F%2F127.0.0.1", url)
            with urllib.request.urlopen(flow.redirect_uri + "?code=CODE1&state=" + flow.state,
                                        timeout=10) as r:
                page = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("연결", page)
            tok = flow.wait(timeout=10)
        finally:
            flow.close()
        self.assertIn("code=CODE1", self.seen["body"])
        self.assertIn("code_verifier=", self.seen["body"])
        self.assertEqual(tok["channel"]["title"], "테스트 채널")
        self.assertTrue(yt.is_connected())
        self.assertTrue(os.path.isfile(yt.token_path()))
        self.assertEqual(yt.status()["channel"]["title"], "테스트 채널")

    def test_wrong_state_is_rejected(self):
        client = yt.load_client()
        flow = yt.LoopbackFlow(client, log=lambda *_: None)
        flow.serve()
        try:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(flow.redirect_uri + "?code=CODE1&state=WRONG", timeout=10)
            self.assertEqual(ctx.exception.code, 400)
            with self.assertRaises(yt.YouTubeError):
                flow.wait(timeout=10)
        finally:
            flow.close()
        self.assertFalse(yt.is_connected())

    def test_manual_code_completion(self):
        flow = yt.connect(log=lambda *_: None, open_browser=False)
        try:
            data = yt.complete_manual("http://127.0.0.1:%d/oauth2callback?code=XYZ&state=%s"
                                      % (flow["port"], flow["state"]), log=lambda *_: None,
                                      state=flow["state"])
        finally:
            for f in list(yt._FLOWS.values()):
                f.close()
            yt._FLOWS.clear()
        self.assertEqual(data["channel"]["title"], "테스트 채널")
        self.assertTrue(yt.is_connected())


class BatchQueueTest(unittest.TestCase):
    """완전 자동 배치 큐 — 실제 렌더링 없이 run_pipeline을 대치해 시험한다."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self._base, self._set = util.BASE, util.SETTINGS_PATH
        self._run, self._up = srv.run_pipeline, auto.upload_episode
        self._running = dict(srv.RUNNING)
        util.BASE = self.td
        util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util.save_settings(dict(util.DEFAULT_SETTINGS, geminiKeys=["K"]))
        self.uploads = []
        srv.run_pipeline = self._fake_pipeline
        real = self._up

        def wrapper(result, action="unlisted", publish_at=None, log=print, uploader=None, token=None,
                    commenter=None, comment=True, mode=None):
            return real(result, action, publish_at, log=log, uploader=self._fake_uploader,
                        token=token, commenter=commenter, comment=comment, mode=mode)
        auto.upload_episode = wrapper

    def tearDown(self):
        util.BASE, util.SETTINGS_PATH = self._base, self._set
        srv.run_pipeline, auto.upload_episode = self._run, self._up
        srv.RUNNING.clear()
        srv.RUNNING.update(self._running)
        shutil.rmtree(self.td, ignore_errors=True)

    def _fake_pipeline(self, job, plan_override=None, script_override=None):
        folder = os.path.join(self.td, "ep_" + job.id)
        util.ensure_dir(folder)
        for n in ("본편.mp4", "쇼츠_예고편.mp4", "썸네일.png"):
            with open(os.path.join(folder, n), "wb") as f:
                f.write(b"x")
        job.folder = folder
        job.result = {"title": "제목 " + job.input, "titles": ["제목 " + job.input],
                      "description": "설명", "hashtags": ["#역사"], "tags": ["역사"],
                      "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
                      "thumbnail": "썸네일.png", "folder": folder, "duration": 300}
        job.status = "done"

    def _fake_uploader(self, path, title, description, tags=None, privacy="unlisted",
                       publish_at=None, thumbnail_path="", log=print, token=None):
        self.uploads.append({"path": path, "title": title, "desc": description,
                             "privacy": privacy, "publish_at": publish_at,
                             "thumb": thumbnail_path})
        n = len(self.uploads)
        return {"videoId": "v%d" % n, "url": "https://youtu.be/v%d" % n,
                "privacy": privacy, "publishAt": publish_at or "",
                "thumbnail": bool(thumbnail_path), "title": title}

    def _batch(self, plan, topics=("주제A", "주제B", "주제C")):
        return srv.BatchJob([{"title": t, "hook": ""} for t in topics], 5,
                            {"shorts": True, "sceneSec": 12}, plan)

    def test_local_batch_runs_queue(self):
        b = self._batch(auto.plan_batch(3, "local"))
        srv.run_batch(b)
        self.assertEqual(b.status, "done", b.logs)
        self.assertEqual([e["status"] for e in b.episodes], ["done", "done", "done"])
        self.assertEqual([e["title"] for e in b.episodes], ["제목 주제A", "제목 주제B", "제목 주제C"])
        self.assertEqual(self.uploads, [])
        self.assertTrue(all(e["upload"]["status"] == "skipped" for e in b.episodes))
        hist = auto.load_history()
        self.assertEqual([h["title"] for h in hist], ["제목 주제A", "제목 주제B", "제목 주제C"])
        self.assertEqual(b.overall(), 100.0)

    def test_unlisted_without_connection_skips_upload(self):
        b = self._batch(auto.plan_batch(1, "unlisted"), topics=("주제A",))
        srv.run_batch(b)
        self.assertEqual(b.status, "done")
        self.assertEqual(b.episodes[0]["upload"]["status"], "skipped")
        self.assertIn("유튜브", b.episodes[0]["upload"]["reason"])
        self.assertEqual(self.uploads, [])
        self.assertTrue(any("연결되어 있지 않아" in x for x in b.logs))

    def test_scheduled_batch_uploads_main_and_shorts(self):
        util.write_json(os.path.join(self.td, "youtube_token.json"),
                        {"access_token": "AT", "refresh_token": "RT",
                         "expires_at": time.time() + 9999})
        plan = auto.plan_batch(3, "scheduled", "2026-12-20", 2, 10)
        b = self._batch(plan)
        srv.run_batch(b)
        self.assertEqual(b.status, "done", b.logs)
        self.assertEqual(len(self.uploads), 6)          # 편마다 본편 + 예고편
        self.assertEqual(self.uploads[0]["publish_at"], plan["slots"][0])
        self.assertEqual(self.uploads[2]["publish_at"], plan["slots"][1])
        self.assertEqual(self.uploads[4]["publish_at"], plan["slots"][2])
        self.assertEqual(self.uploads[0]["privacy"], "private")
        self.assertIn("youtu.be/v1", self.uploads[1]["desc"])   # 예고편 → 본편 링크
        self.assertIn("#Shorts", self.uploads[1]["title"])
        self.assertEqual(b.episodes[0]["upload"]["status"], "done")
        self.assertEqual(b.episodes[1]["upload"]["publishAt"], plan["slots"][1])
        self.assertEqual(b.episodes[2]["upload"]["publishAt"], plan["slots"][2])
        hist = auto.load_history()
        self.assertEqual(len(hist), 3)
        self.assertEqual(hist[0]["publishAt"], plan["slots"][0])
        self.assertEqual(hist[1]["videoId"], "v3")

    def test_stop_before_start(self):
        b = self._batch(auto.plan_batch(3, "local"))
        b.stop_ev.set()
        srv.run_batch(b)
        self.assertEqual(b.status, "cancelled")
        self.assertTrue(all(e["status"] == "pending" for e in b.episodes))

    def test_upload_failure_marks_episode_but_continues(self):
        util.write_json(os.path.join(self.td, "youtube_token.json"),
                        {"access_token": "AT", "refresh_token": "RT",
                         "expires_at": time.time() + 9999})

        def boom(*a, **k):
            raise RuntimeError("업로드 한도 초과")
        auto.upload_episode = boom
        b = self._batch(auto.plan_batch(3, "unlisted"))
        srv.run_batch(b)
        self.assertEqual(b.status, "done")
        self.assertEqual([e["upload"]["status"] for e in b.episodes], ["error", "error", "error"])
        self.assertTrue(any("업로드 실패" in x for x in b.logs))

    def test_batch_state_payload(self):
        b = self._batch(auto.plan_batch(3, "local"))
        srv.run_batch(b)
        st = b.state()
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["count"], 3)
        self.assertEqual(st["overall"], 100.0)
        self.assertEqual(len(st["episodes"]), 3)
        self.assertEqual(st["action"], "local")
        self.assertIn("logs", st)


if __name__ == "__main__":
    unittest.main(verbosity=2)
