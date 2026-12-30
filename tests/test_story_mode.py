# -*- coding: utf-8 -*-
"""v2.3.0 — 「웹툰·실화 스토리」 모드 + 하단 자막 + 채널 분리 + 첫 댓글 + 알고리즘 장치 시험.

    python -m unittest tests.test_story_mode -v
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import auto as auto_mod
from engine import images as img_mod
from engine import script as script_mod
from engine import story as story_mod
from engine import subtitle as sub_mod
from engine import thumbnail as thumb_mod
from engine import util
from engine import video as video_mod
from engine import youtube_upload as yt_mod

SERVER_PATH = os.path.join(ROOT, "서버.py")


def load_server(name="srv_story"):
    spec = importlib.util.spec_from_file_location(name, SERVER_PATH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


srv = load_server()


class FakeGemini:
    """Gemini 대역 — 프롬프트를 기록하고 정해진 JSON을 돌려준다."""

    prompts = []

    def __init__(self, keys=None, log=print):
        self.log = log

    def generate(self, prompt, **kw):
        FakeGemini.prompts.append(prompt)
        if "설계도" in prompt:
            return ('{"title": "부재중 전화 41통", "hook": "부재중 전화가 마흔한 통이었다.",'
                    ' "scenes": [' + ",".join(
                        '{"heading": "장면%d", "keyword_ko": "정산", "keyword_en": "settlement",'
                        ' "shot": "medium", "imagePromptEn": "a Korean staff member in a small office"}'
                        % i for i in range(1, 13)) + "]}"
            )
        if "업로드 세트" in prompt:
            return ('{"titles": ["메인 제목", "숫자형 41통", "호기심형 그날 밤", "반전형 마지막 줄"],'
                    ' "thumbnail_lines": ["41통의 전화"], "thumbnail_alt_lines": ["정산표의 비밀"],'
                    ' "description": "설명입니다.",'
                    ' "hashtags": ["#실화", "#이슈", "#웹툰", "#정산", "#가맹점", "#여섯번째"],'
                    ' "tags": ["가맹점", "정산"], "playlist": "실화", "pinned_comment": "어떻게 보셨나요?"}')
        # 대본: 장면마다 한 문단
        lines = []
        for i in range(1, 13):
            lines.append("[장면: 정산 | settlement]")
            lines.append("부재중 전화가 마흔한 통이었습니다. 그중 서른두 통이 같은 번호였죠. 나는 그날 밤 장부를 폈습니다.")
        return "\n".join(lines)


class StoryStyleTest(unittest.TestCase):
    def setUp(self):
        FakeGemini.prompts = []
        # v2.3.16 — 이 시험들은 '편집 다큐 일러스트' 화풍의 규칙을 지킨다 (기본 화풍은 실사 시네마틱)
        img_mod.set_look("editorial")


    def tearDown(self):
        img_mod.set_look("cinematic")

    def test_mode_and_preset_normalize(self):
        self.assertEqual(story_mod.normalize_mode("story"), "story")
        self.assertEqual(story_mod.normalize_mode("웹툰"), "history")
        self.assertFalse(story_mod.is_story(""))
        self.assertEqual(story_mod.normalize_preset("business", "story"), "business")
        self.assertEqual(story_mod.normalize_preset("business", "history"), "")
        # v2.3.78 — story 기본 프리셋 = 현대 인생사연(senior), issue 는 명시할 때만
        self.assertEqual(story_mod.normalize_preset("", "story"), "senior")
        self.assertEqual(story_mod.normalize_preset("issue", "story"), "issue")

    def test_webtoon_prompt_person(self):
        sc = {"imagePromptEn": "a Korean sales manager in his 50s holding receipts in a small office",
              "keyword_ko": "영업본부장"}
        p = story_mod.webtoon_prompt(sc, 0, "issue")
        self.assertIn("manhwa webtoon panel", p)
        self.assertIn("thick ink outlines", p)
        self.assertIn("medium shot of", p)   # v2.3.3 — 얼굴 클로즈업보다 상황이 보이는 구도
        self.assertIn("no speech bubble", p)
        self.assertIn("no text", p)
        self.assertLessEqual(len(p), 700)
        self.assertIn("holding receipts", p)          # 문장이 중간에서 잘리지 않는다
        self.assertNotIn("\n", p)

    def test_webtoon_prompt_scene_and_business(self):
        sc = {"imagePromptEn": "a small toast shop counter at dawn",
              "keyword_ko": "매장"}
        p = story_mod.webtoon_prompt(sc, 1, "issue")
        self.assertIn("manhwa webtoon panel", p)
        self.assertNotIn("close-up bust shot", p)
        b = story_mod.webtoon_prompt(sc, 1, "business")
        self.assertIn("ledger", b)

    def test_paid_prompt_uses_webtoon_style_in_story_only(self):
        sc = {"imagePromptEn": "a Korean owner at a shop counter", "shot": "medium"}
        story_p = img_mod.scene_prompt(sc, 0, mode="story", preset="issue")
        self.assertIn("Korean webtoon style digital illustration", story_p)
        self.assertIn("no speech bubble", story_p)
        self.assertNotIn("cinematic film still", story_p)
        # v2.3.78 — story 기본(현대 인생사연)은 웹툰 화풍이 아니라 뒷모습·실루엣·풍경 스틸
        senior_p = img_mod.scene_prompt(sc, 0, mode="story")
        self.assertIn("back view", senior_p)
        self.assertNotIn("webtoon", senior_p.lower())
        hist_p = img_mod.scene_prompt(sc, 0, mode="history")
        self.assertIn("modern high-definition historical documentary illustration", hist_p)

    def test_free_prompt_switches_style(self):
        sc = {"imagePromptEn": "a Korean manager in a small office", "shot": "medium"}
        self.assertIn("manhwa webtoon panel", img_mod.free_ai_prompt(sc, 0, mode="story", preset="issue"))
        self.assertIn("back view", img_mod.free_ai_prompt(sc, 0, mode="story"))
        self.assertIn("modern Korean historical documentary illustration",
                      img_mod.free_ai_prompt(sc, 0, mode="history"))

    def test_script_rules_first_person_and_ending_ban(self):
        r = story_mod.script_rules("story", "issue")
        self.assertIn("1인칭", r)
        self.assertIn("시청해 주셔서 감사합니다", r)      # 금지어로 명시
        self.assertNotIn("장부 숫자로 파고드는", r)
        b = story_mod.script_rules("story", "business")
        self.assertIn("사업·장부 팩트 분석", b)
        self.assertEqual(story_mod.script_rules("history"), "")

    def test_notices_and_comments(self):
        # v2.3.78 — story 기본(현대 인생사연)은 SENIOR_NOTICE 한 줄
        n = story_mod.notices("story")
        self.assertEqual(n, [story_mod.SENIOR_NOTICE])
        self.assertTrue(any("AI" in x for x in n))
        # issue 프리셋은 기존 고지 2줄 그대로
        n_issue = story_mod.notices("story", preset="issue")
        self.assertTrue(any(story_mod.FICTION_NOTICE in x for x in n_issue))
        self.assertTrue(any("AI" in x for x in n_issue))
        self.assertEqual(story_mod.notices("history"), [])
        c = story_mod.first_comment("story", "제목", "https://youtu.be/x")
        self.assertIn("댓글", c)
        self.assertNotIn("구독", c)
        sc = story_mod.shorts_comment("https://youtu.be/x", "본편 제목")
        self.assertIn("본편 전체 보기 https://youtu.be/x", sc)


class ScriptPromptTest(unittest.TestCase):
    def setUp(self):
        FakeGemini.prompts = []

    def test_plan_prompt_story(self):
        plan = script_mod.plan_scenes(FakeGemini(), "자료", "이삭토스트 정산", 5, 12,
                                      log=lambda *_: None, mode="story", preset="business")
        p = FakeGemini.prompts[0]
        self.assertIn("웹툰", p)
        self.assertIn("1인칭", p)
        self.assertIn("no speech bubble", p)
        self.assertIn("사업·장부 팩트 분석", p)
        self.assertEqual(plan["mode"], "story")
        self.assertEqual(plan["preset"], "business")
        self.assertEqual(len(plan["scenes"]), 12)

    def test_plan_prompt_history_keeps_cinematic(self):
        script_mod.plan_scenes(FakeGemini(), "자료", "살수대첩", 5, 12, log=lambda *_: None)
        p = FakeGemini.prompts[0]
        self.assertIn("역사 다큐", p)
        self.assertIn("cinematic", p)
        self.assertNotIn("1인칭", p)
        self.assertIn("감사합니다", p)                 # 엔딩 금지 규칙(전 모드 공통)

    def test_write_prompts_have_mid_reversal_and_ending(self):
        plan = script_mod.plan_scenes(FakeGemini(), "자료", "이삭토스트", 5, 12,
                                      log=lambda *_: None, mode="story")
        FakeGemini.prompts = []
        scenes = script_mod.write_scenes(FakeGemini(), plan, "자료", 5, 60,
                                         log=lambda *_: None, mode="story")
        joined = "\n".join(FakeGemini.prompts)
        self.assertIn("중반부 — 재환기", joined)
        self.assertIn("마지막 묶음 — 엔딩", joined)
        self.assertIn("1인칭 화자", joined)
        self.assertGreaterEqual(len(scenes), 10)


class SubtitleTest(unittest.TestCase):
    def test_split_and_emphasis(self):
        cues = sub_mod.split_cues("부재중 전화가 마흔한 통이었다. 새벽 세 시, 그중 서른두 통이 같은 번호였습니다.")
        self.assertTrue(cues)
        self.assertTrue(all(len(c) <= sub_mod.CUE_LIMIT for c in cues))
        e = sub_mod.emphasize("월 매출 3,200만 원, 원가 40%")
        self.assertIn("\\c&H00D6FF&", e)
        self.assertIn("3,200만 원", e)
        self.assertIn("40%", e)

    def test_cues_time_monotonic(self):
        audios = [{"duration": 12.0, "text": "첫 번째 문장입니다. 두 번째 문장이고 조금 더 깁니다."},
                  {"duration": 8.0, "text": "다음 장면의 문장입니다."}]
        got = sub_mod.build_cues(audios, gap=0.8, tail=1.6)
        self.assertEqual(len(got["scenes"]), 2)
        for scene in got["scenes"]:
            for a, b in zip(scene, scene[1:]):
                self.assertLessEqual(a["start"], b["start"])
            self.assertLessEqual(scene[-1]["end"], 12.0 + 1.6 + 0.01)
        glob = got["all"]
        self.assertLessEqual(glob[0]["start"], 0.01)
        self.assertTrue(glob[-1]["start"] > 12.0)

    def test_ass_and_srt_files(self):
        tmp = tempfile.mkdtemp()
        try:
            cues = [{"start": 0.0, "end": 2.0, "text": "부재중 전화 41통"},
                    {"start": 2.2, "end": 5.0, "text": "새벽 세 시"}]
            ass = sub_mod.write_ass(cues, os.path.join(tmp, "s.ass"))
            body = open(ass, encoding="utf-8").read()
            self.assertIn("BorderStyle", body)
            self.assertIn(",3,16,0,2,", body)          # 반투명 박스 + 하단 중앙
            self.assertIn("&H8C000000", body)
            self.assertIn("Dialogue: 0,0:00:00.00,0:00:02.00", body)
            self.assertIn("41", body)
            srt = sub_mod.write_srt(cues, os.path.join(tmp, "s.srt"))
            s = open(srt, encoding="utf-8").read()
            self.assertIn("00:00:00,000 --> 00:00:02,000", s)
            fa = sub_mod.filter_arg(ass, tmp)
            self.assertTrue(fa.startswith("subtitles=filename="))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_caption_pngs_are_drawn(self):
        tmp = tempfile.mkdtemp()
        try:
            cues = [[{"start": 0.0, "end": 1.5, "text": "부재중 전화 41통"},
                     {"start": 1.5, "end": 3.0, "text": "정산표의 비밀"}]]
            rows = sub_mod.render_scene_pngs(cues, os.path.join(tmp, "자막"))
            self.assertEqual(len(rows[0]), 2)
            im = Image.open(rows[0][0]["png"])
            self.assertEqual(im.size, (1920, 1080))
            self.assertEqual(im.mode, "RGBA")
            # 자막이 실제로 그려졌는지: 아래쪽 영역에 불투명 픽셀이 있어야 한다
            alpha = im.split()[-1]
            box = alpha.crop((0, 900, 1920, 1080))
            self.assertGreater(max(box.getdata()), 200)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_burn_cues_command(self):
        tmp = tempfile.mkdtemp()
        try:
            img = os.path.join(tmp, "a.png")
            Image.new("RGBA", (1920, 1080), (0, 0, 0, 0)).save(img)
            seen = {}

            def fake_run(cmd, **kw):
                seen["cmd"] = cmd
                open(os.path.join(kw.get("cwd") or ".", cmd[-1]), "wb").write(b"x")
                return 0

            old = video_mod.run
            video_mod.run = fake_run
            try:
                video_mod.burn_cues("ffmpeg", tmp, "src.mp4",
                                    [{"png": img, "start": 0.0, "end": 1.5}],
                                    "out.mp4", log=lambda *_: None, ffprobe="ffprobe")
            finally:
                video_mod.run = old
            joined = " ".join(str(x) for x in seen["cmd"])
            self.assertIn("overlay=0:0:enable='between(t,0.00,1.50)'", joined)
            self.assertIn("-filter_complex", joined)
            self.assertIn("format=yuv420p", joined)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class AutoTest(unittest.TestCase):
    def test_golden_slots(self):
        from datetime import datetime
        tz = auto_mod.KST
        sun = datetime(2026, 12, 13, 23, 0, tzinfo=tz)
        slots = auto_mod.golden_slots(4, now=sun)
        self.assertEqual(len(slots), 4)
        self.assertIn("2026-12-14T07:30:00+09:00", slots[0])   # 월요일 아침
        self.assertIn("2026-12-14T18:30:00+09:00", slots[1])
        sat = datetime(2026, 12, 19, 8, 0, tzinfo=tz)          # 토요일
        self.assertIn("2026-12-19T09:30:00+09:00", auto_mod.golden_slots(1, now=sat)[0])
        plan = auto_mod.plan_batch(3, "golden")
        self.assertEqual(plan["action"], "golden")
        self.assertEqual(len(plan["slots"]), 3)
        self.assertIn("황금", plan["label"])

    def test_upload_payload_story_notice_and_hashtags(self):
        r = {"title": "제목", "titles": ["제목"], "description": "설명", "preset": "issue",
             "hashtags": ["#1", "#2", "#3", "#4", "#5", "#6"], "mode": "story",
             "folder": "/tmp"}
        p = auto_mod.upload_payload(r)
        self.assertIn(story_mod.FICTION_NOTICE, p["description"])
        self.assertLessEqual(len(p["hashtags"]), 5)

    def test_upload_episode_posts_comments(self):
        tmp = tempfile.mkdtemp()
        try:
            video = os.path.join(tmp, "본편.mp4")
            open(video, "wb").write(b"x")
            open(os.path.join(tmp, "쇼츠_예고편.mp4"), "wb").write(b"x")
            calls = []

            def uploader(path, title, desc, **kw):
                calls.append(("upload", os.path.basename(path)))
                return {"videoId": "vid%d" % len(calls), "url": "https://youtu.be/vid%d" % len(calls),
                        "privacy": kw.get("privacy"), "publishAt": kw.get("publish_at") or ""}

            def commenter(video_id, text, **kw):
                calls.append(("comment", video_id, text))
                return {"posted": True, "pinned": False}

            result = {"title": "제목", "titles": ["제목"], "description": "설명",
                      "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4", "folder": tmp, "mode": "story"}
            out = auto_mod.upload_episode(result, "golden", log=lambda *_: None,
                                          uploader=uploader, commenter=commenter)
            self.assertEqual(out["status"], "done")
            self.assertTrue(out["publishAt"])
            self.assertTrue(out["comment"]["posted"])
            self.assertTrue(any(c[0] == "comment" and "본편 전체 보기" in c[2] for c in calls))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_upload_episode_survives_comment_failure(self):
        tmp = tempfile.mkdtemp()
        try:
            open(os.path.join(tmp, "본편.mp4"), "wb").write(b"x")

            def uploader(path, title, desc, **kw):
                return {"videoId": "v", "url": "https://youtu.be/v"}

            def commenter(*a, **kw):
                raise RuntimeError("권한 없음")

            out = auto_mod.upload_episode({"title": "t", "titles": ["t"], "video": "본편.mp4",
                                           "folder": tmp}, "unlisted", log=lambda *_: None,
                                          uploader=uploader, commenter=commenter)
            self.assertEqual(out["status"], "done")
            self.assertIn("error", out["comment"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class YoutubeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old_base = util.BASE
        util.BASE = self.tmp

    def tearDown(self):
        util.BASE = self.old_base
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_token_files_are_separate_and_migrate(self):
        self.assertTrue(yt_mod.token_path("history").endswith("youtube_token_history.json"))
        self.assertTrue(yt_mod.token_path("story").endswith("youtube_token_story.json"))
        legacy = os.path.join(self.tmp, "youtube_token.json")
        with open(legacy, "w", encoding="utf-8") as f:
            f.write('{"refresh_token": "old"}')
        self.assertTrue(os.path.isfile(yt_mod.token_path("history")))
        self.assertFalse(os.path.isfile(legacy))
        self.assertEqual(yt_mod.load_token("history")["refresh_token"], "old")
        self.assertEqual(yt_mod.load_token("story"), {})

    def test_can_comment_scope(self):
        yt_mod.save_token({"access_token": "a", "scope": "https://www.googleapis.com/auth/youtube.upload"},
                          "story")
        self.assertFalse(yt_mod.can_comment("story"))
        yt_mod.save_token({"access_token": "a", "scope": "https://www.googleapis.com/auth/youtube.force-ssl"},
                          "story")
        self.assertTrue(yt_mod.can_comment("story"))

    def test_post_comment_payload(self):
        import time as _t
        yt_mod.save_token({"access_token": "tok", "expires_at": _t.time() + 3000,
                           "scope": yt_mod.COMMENT_SCOPE}, "story")
        seen = {}

        def fake_http(method, url, data=None, headers=None, timeout=120):
            seen["url"], seen["data"], seen["auth"] = url, data, headers.get("Authorization")
            return 200, {}, b'{"id": "cid1", "snippet": {"topLevelComment": {"id": "c1"}}}'

        old = yt_mod._http
        yt_mod._http = fake_http
        try:
            got = yt_mod.post_comment("vid123", "안녕하세요, 끝까지 봐 주셔서 고맙습니다.", mode="story")
        finally:
            yt_mod._http = old
        self.assertIn("commentThreads", seen["url"])
        self.assertIn(b'"videoId": "vid123"', seen["data"])
        self.assertEqual(seen["auth"], "Bearer tok")
        self.assertTrue(got["posted"])
        self.assertFalse(got["pinned"])
        self.assertIn("고정", got["pinHint"])

    def test_post_comment_needs_scope(self):
        yt_mod.save_token({"access_token": "tok", "scope": "https://www.googleapis.com/auth/youtube.upload"},
                          "story")
        with self.assertRaises(yt_mod.YouTubeError):
            yt_mod.post_comment("vid", "text", mode="story")

    def test_status_per_mode(self):
        yt_mod.save_token({"access_token": "tok", "refresh_token": "r",
                           "scope": yt_mod.COMMENT_SCOPE, "channel": {"title": "웹툰채널"}}, "story")
        st = yt_mod.status("story")
        self.assertTrue(st["connected"])
        self.assertTrue(st["canComment"])
        self.assertEqual(st["channel"]["title"], "웹툰채널")
        self.assertEqual(st["tokenFile"], "youtube_token_story.json")
        self.assertFalse(yt_mod.status("history")["connected"])


class ServerTest(unittest.TestCase):
    def test_chapters_start_at_zero_with_real_headings(self):
        plan = {"scenes": [{"heading": "부재중 전화 %d" % i} for i in range(1, 13)]}
        scene_plan = [{"duration": 32.0} for _ in range(12)]
        ch = srv._chapters(scene_plan, plan, [])
        self.assertEqual(ch[0]["t"], 0)
        self.assertEqual(ch[0]["label"], "부재중 전화 1")
        self.assertGreaterEqual(len(ch), 3)
        self.assertEqual(ch, sorted(ch, key=lambda c: c["t"]))

    def test_description_has_chapters_notices_hashtags(self):
        meta = {"description": "설명", "preset": "issue", "hashtags": ["#1", "#2", "#3", "#4", "#5", "#6"]}
        chapters = [{"t": 0, "label": "시작"}, {"t": 130, "label": "반전"}]
        d = srv._description_text(meta, chapters, {"pages": []}, None, mode="story")
        self.assertIn("00:00 시작", d)
        self.assertIn("02:10 반전", d)
        self.assertIn(story_mod.FICTION_NOTICE, d)
        self.assertNotIn("#6", d)
        hist = srv._description_text(meta, chapters, {"pages": []}, None, mode="history")
        self.assertNotIn(story_mod.FICTION_NOTICE, hist)

    def test_meta_alt_titles_and_thumbnail_lines(self):
        old = script_mod.Gemini
        script_mod.Gemini = FakeGemini
        try:
            meta = srv._make_meta({"geminiKeys": ["k"]}, {"title": "메인 제목", "scenes": []},
                                  [{"text": "본문"}], {}, 5, mode="story", preset="business")
        finally:
            script_mod.Gemini = old
        self.assertEqual(len(meta["titles"]), 4)
        self.assertIn("숫자형 41통", meta["titles"])
        self.assertTrue(meta["thumbnail_alt_lines"])
        self.assertLessEqual(len(meta["hashtags"]), 5)

    def test_thumbnail_variants_two_files(self):
        tmp = tempfile.mkdtemp()
        try:
            src = os.path.join(tmp, "src.jpg")
            Image.new("RGB", (1024, 576), (120, 90, 60)).save(src, "JPEG")
            got = thumb_mod.make_variants(src, tmp, ["41통의 전화"], ["정산표의 비밀"])
            self.assertTrue(got["a"] and os.path.isfile(got["a"]))
            self.assertTrue(got["b"] and os.path.isfile(got["b"]))
            self.assertNotEqual(os.path.basename(got["a"]), os.path.basename(got["b"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_state_payload_mode_fields(self):
        st = srv.state_payload()
        for k in ("mode", "storyPreset", "storySubs", "autoComment", "modes", "storyPresets",
                  "goldenHours", "youtube", "youtubeByMode", "commentHint"):
            self.assertIn(k, st)
        # v2.3.1 — 🏃 스틱맨 비교·설명 모드가 세 번째로 붙었다
        # v2.3.23 — 🌙 수면 낭독 · 📊 랭킹 차트 모드가 네 번째·다섯 번째로 붙었다
        # v2.3.34 — 📚 교양·철학 만화 정리 모드가 여덟 번째로 붙었다
        self.assertEqual([m["key"] for m in st["modes"]],
                         ["history", "story", "stickman", "sleep", "chart", "infographic", "health", "essay"])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 없음")
class RenderSubtitleTest(unittest.TestCase):
    def test_render_burns_subtitles(self):
        tmp = tempfile.mkdtemp()
        try:
            from engine.util import find_ffmpeg
            ffmpeg, ffprobe = find_ffmpeg(lambda *_: None)
            if not ffmpeg:
                self.skipTest("ffmpeg 없음")
            imgs = []
            for i, color in enumerate([(120, 80, 60), (60, 90, 120)]):
                p = os.path.join(tmp, "img%d.jpg" % i)
                Image.new("RGB", (1024, 576), color).save(p, "JPEG")
                imgs.append(p)
            subs_dir = os.path.join(tmp, "자막")
            cues = [[{"start": 0.0, "end": 1.5, "text": "부재중 전화 41통"}],
                    [{"start": 0.0, "end": 1.5, "text": "정산표의 비밀"}]]
            png_rows = sub_mod.render_scene_pngs(cues, subs_dir)
            # 무음 오디오
            wav = os.path.join(tmp, "a.wav")
            video_mod.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                           "anullsrc=r=48000:cl=mono", "-t", "4", wav], check=True)
            plan = [{"image": imgs[0], "duration": 2.0, "cues": png_rows[0]},
                    {"image": imgs[1], "duration": 2.0, "cues": png_rows[1]}]
            out = video_mod.render(plan, tmp, wav, log=lambda *_: None)
            self.assertTrue(os.path.isfile(out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
