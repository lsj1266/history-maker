# -*- coding: utf-8 -*-
"""v2.3.8 — 🎙️ 잘듣세 스토리 연결 + 가공 대본↔그림·영상 장면 매핑 회귀 시험.

성재님(2026-12-15 12:03)
  "이지선성우가읽어주는 거 기반으로 스토리를 가공해줬으면좋겠어" → "기능에 넣어" → "영상이랑 가공대본 잘매핑하고"

이 판에서 잠그는 것
 1. 잘듣세 채널 알아보기 — 실제 핸들은 `@잘듣세`(한글)이고 `@jaldeutse` 는 404 다.
    이름·별칭(`잘듣세`·`jaldeutse`·`source: jaldeutse`)으로 채널 요청을 알아본다.
 2. 채널 RSS 파싱 — 영상 번호·제목·게시일·요약·조회수.
 3. 채널 /videos 페이지 파싱 — RSS 가 막혔을 때의 차선책(길이 배지 포함).
 4. 목록 캐시 — 30분 안에는 다시 부르지 않고, 실패하면 마지막 목록으로 버틴다.
 5. '이미 만든 영상' 기록 — ✅ 표시되고 자동 선정에서 빠진다. 모두 만들었으면 안내.
 6. 원격 명령 — topic "잘듣세" / source "jaldeutse" 로 아직 안 만든 영상을 스스로 고른다.
 7. 장면 매핑 — 지역·시대·증명사진·추상배경·사물누락을 찾아 대사에 맞게 다시 쓴다.
 8. 카메라 — 문서=훑기, 장소=패닝, 인물=줌인, 군중=줌아웃. video._motion 이 그 값을 쓴다.
 9. 화면·서버 배선 — 🎙️ 버튼·칩·/api/jaldeutse/videos·자막 없는 잘듣세 목차 처리.
10. 버전 2.3.8.

    python -m unittest tests.test_v238_jaldeutse_mapping -v
"""
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod           # noqa: E402
from engine import remote_cmd as remote_mod   # noqa: E402
from engine import scenemap as sm             # noqa: E402
from engine import util as util_mod           # noqa: E402
from engine import youtube_upload as yt_mod   # noqa: E402
from engine import version as version_mod     # noqa: E402
from engine import video as video_mod         # noqa: E402
from engine import ytstory as yt              # noqa: E402

spec = importlib.util.spec_from_file_location("srv_v238", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


def read_text(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


HTML = read_text(os.path.join(ROOT, "index.html"))
SERVER = read_text(os.path.join(ROOT, "서버.py"))
README = read_text(os.path.join(ROOT, "README_사용법.md"))

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <title>잘듣세 - 잘 때 듣는 세계사</title>
 <yt:channelId>gMppGtIOm5KrXqTHcWwjvA</yt:channelId>
 <entry>
  <yt:videoId>guI6c2VmfHI</yt:videoId>
  <title>🌕잘 때 듣는 [듄] 1만 년의 세계관</title>
  <published>2026-12-13T12:30:16+00:00</published>
  <media:group>
   <media:title>🌕잘 때 듣는 [듄] 1만 년의 세계관</media:title>
   <media:description>🌙 오늘 이야기 요약&#10;🎬 타임라인&#10;00:00 | 프롤로그&#10;01:14 | 버틀레리안 지하드</media:description>
   <media:community><media:statistics views="104231"/></media:community>
  </media:group>
 </entry>
 <entry>
  <yt:videoId>R2wJD6wG_Y8</yt:videoId>
  <title>🌑영조는 왜 아들을 죽였나? 조선 왕실 최대의 비극</title>
  <published>2026-11-18T12:30:16+00:00</published>
  <media:group>
   <media:title>🌑영조는 왜 아들을 죽였나?</media:title>
   <media:description>사도세자 이야기</media:description>
   <media:community><media:statistics views="55000"/></media:community>
  </media:group>
 </entry>
</feed>
"""

PAGE = """<html><script>var ytInitialData = {"contents":{"lockupViewModel":{"contentImage":{
"thumbnailViewModel":{"image":{"sources":[{"url":"https://i.ytimg.com/vi/R2wJD6wG_Y8/hq720.jpg"}]},
"overlays":[{"thumbnailBottomOverlayViewModel":{"badges":[{"thumbnailBadgeViewModel":{"text":"1:01:09"}}]}}]}},
"contentId":"R2wJD6wG_Y8","contentType":"LOCKUP_CONTENT_TYPE_VIDEO",
"lockupMetadataViewModel":{"title":{"content":"영조는 왜 아들을 죽였나? 조선 왕실"},"metadata":{"contentMetadataViewModel":{
"metadataRows":[{"metadataParts":[{"text":{"content":"5.5만"},"accessibilityLabel":"조회수 5.5만회"},
{"text":{"content":"3주 전"},"accessibilityLabel":"3주 전"}]}]}}}}}}</script></html>
"""


def _tmp_path(name="used.json"):
    d = tempfile.mkdtemp(prefix="hm238_")
    return os.path.join(d, name)


# ------------------------------------------------------------------ 1. 채널 알아보기
class ChannelTest(unittest.TestCase):
    def test_real_channel_id_is_known(self):
        self.assertEqual(yt.JALDEUTSE_ID, "UCgMppGtIOm5KrXqTHcWwjvA")
        self.assertIn("잘듣세", yt.JALDEUTSE_NAME)
        self.assertIn("%", yt.JALDEUTSE_HANDLE_URL)     # 한글 핸들은 URL 인코딩된다

    def test_channel_request_aliases(self):
        for text in ("잘듣세", "@잘듣세", "jaldeutse", "@jaldeutse", "잘 때 듣는 세계사", "이지선"):
            self.assertTrue(yt.channel_request(text)["channel"], text)
        self.assertTrue(yt.channel_request("", "jaldeutse")["channel"])
        self.assertTrue(yt.channel_request("", "잘듣세")["channel"])

    def test_not_channel_request(self):
        self.assertFalse(yt.channel_request("")["channel"])
        self.assertFalse(yt.channel_request("경주 신라 로마 유리잔")["channel"])
        # 영상 주소는 채널 요청이 아니다 — 그 영상을 그대로 쓴다
        self.assertFalse(yt.channel_request("https://youtu.be/e3jNNXROb5E")["channel"])

    def test_keyword_after_channel_name(self):
        self.assertEqual(yt.channel_request("잘듣세 로마")["keyword"], "로마")
        self.assertEqual(yt.channel_request("잘듣세")["keyword"], "")
        self.assertEqual(yt.channel_request("잘듣세 최신")["keyword"], "")

    def test_resolve_returns_known_id_without_network(self):
        # 잘듣세면 네트워크를 타지 않는다(즉시)
        self.assertEqual(yt.resolve_channel_id("잘듣세"), yt.JALDEUTSE_ID)
        self.assertEqual(yt.resolve_channel_id(""), yt.JALDEUTSE_ID)


# ------------------------------------------------------------------ 2. RSS
class FeedTest(unittest.TestCase):
    def setUp(self):
        self._orig = yt.list_cache_path
        yt.list_cache_path = lambda: _tmp_path("list.json")

    def tearDown(self):
        yt.list_cache_path = self._orig
    def test_parse_feed(self):
        d = yt.parse_feed(FEED)
        self.assertEqual(d["name"], "잘듣세 - 잘 때 듣는 세계사")
        self.assertEqual(d["channelId"], "UCgMppGtIOm5KrXqTHcWwjvA")
        self.assertEqual(len(d["videos"]), 2)
        v = d["videos"][0]
        self.assertEqual(v["videoId"], "guI6c2VmfHI")
        self.assertEqual(v["url"], "https://www.youtube.com/watch?v=guI6c2VmfHI")
        self.assertEqual(v["published"], "2026-12-13")
        self.assertEqual(v["views"], 104231)
        self.assertIn("타임라인", v["summary"])

    def test_parse_feed_limit_and_bad_input(self):
        self.assertEqual(len(yt.parse_feed(FEED, limit=1)["videos"]), 1)
        self.assertEqual(yt.parse_feed("not xml")["videos"], [])
        self.assertEqual(yt.parse_feed("")["videos"], [])

    def test_parse_channel_page(self):
        vids = yt.parse_channel_page(PAGE)
        self.assertEqual(len(vids), 1)
        self.assertEqual(vids[0]["videoId"], "R2wJD6wG_Y8")
        self.assertEqual(vids[0]["lengthText"], "1:01:09")
        self.assertEqual(vids[0]["lengthSec"], 3669)
        self.assertEqual(vids[0]["publishedText"], "3주 전")
        self.assertIn("영조", vids[0]["title"])

    def test_channel_videos_uses_rss_first(self):
        calls = []

        def opener(url, data, headers):
            calls.append(url)
            if "feeds/videos.xml" in url:
                return FEED.encode("utf-8")
            if "/videos" in url:
                return PAGE.encode("utf-8")
            raise AssertionError("예상 밖 요청: " + url)

        res = yt.channel_videos(limit=2, opener=opener, use_cache=False, want_duration=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "rss")
        self.assertEqual(len(res["videos"]), 2)
        # RSS 에 없는 길이는 채널 페이지에서 받아 붙인다
        self.assertEqual(res["videos"][1]["lengthText"], "1:01:09")
        self.assertTrue(any("feeds/videos.xml" in u for u in calls))

    def test_channel_videos_falls_back_to_page(self):
        def opener(url, data, headers):
            if "feeds/videos.xml" in url:
                raise OSError("RSS 막힘")
            return PAGE.encode("utf-8")

        res = yt.channel_videos(limit=2, opener=opener, use_cache=False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "page")
        self.assertEqual(res["videos"][0]["videoId"], "R2wJD6wG_Y8")

    def test_channel_videos_failure_is_safe(self):
        def opener(url, data, headers):
            raise OSError("인터넷 없음")

        self._orig = yt.list_cache_path
        yt.list_cache_path = lambda: _tmp_path("list.json")
        try:
            res = yt.channel_videos(limit=2, opener=opener, use_cache=False)
        finally:
            yt.list_cache_path = self._orig
        self.assertFalse(res["ok"])
        self.assertEqual(res["videos"], [])
        self.assertIn("인터넷 없음", res["error"])


# ------------------------------------------------------------------ 3. 만든 영상 기록
class UsedTest(unittest.TestCase):
    def setUp(self):
        self.path = _tmp_path()
        self._orig = yt.list_cache_path
        yt.list_cache_path = lambda: _tmp_path("list.json")

    def tearDown(self):
        yt.list_cache_path = self._orig

    def test_mark_and_pick(self):
        videos = yt.parse_feed(FEED)["videos"]
        yt.mark_used(videos[0]["videoId"], videos[0]["title"], path=self.path)
        self.assertTrue(yt.is_used(videos[0]["videoId"], path=self.path))
        picked = yt.pick_unused("", path=self.path, videos=videos)
        self.assertEqual([v["videoId"] for v in picked], [videos[1]["videoId"]])

    def test_all_used_returns_empty(self):
        videos = yt.parse_feed(FEED)["videos"]
        for v in videos:
            yt.mark_used(v["videoId"], v["title"], path=self.path)
        self.assertEqual(yt.pick_unused("", path=self.path, videos=videos), [])

    def test_pick_by_keyword(self):
        videos = yt.parse_feed(FEED)["videos"]
        picked = yt.pick_unused("영조", path=self.path, videos=videos)
        self.assertEqual(picked[0]["videoId"], "R2wJD6wG_Y8")
        self.assertEqual(yt.pick_unused("로마", path=self.path, videos=videos), [])

    def test_videos_with_state_marks_made(self):
        videos = yt.parse_feed(FEED)["videos"]
        yt.mark_used(videos[0]["videoId"], "듄", "버틀레리안 지하드", path=self.path)
        state = yt.videos_with_state(limit=2, opener=lambda u, d, h: FEED.encode("utf-8"),
                                     refresh=True, path=self.path)
        made = {v["videoId"]: v["made"] for v in state["videos"]}
        self.assertTrue(made["guI6c2VmfHI"])
        self.assertFalse(made["R2wJD6wG_Y8"])
        self.assertEqual(state["usedCount"], 1)

    def test_invalid_id_not_recorded(self):
        yt.mark_used("", "제목", path=self.path)
        yt.mark_used("short", "제목", path=self.path)
        self.assertEqual(yt.load_used(self.path), {})


# ------------------------------------------------------------------ 4. 자동 선정
class AutoPickTest(unittest.TestCase):
    def setUp(self):
        self.path = _tmp_path()

    def test_request_url_picks_newest_unused(self):
        # v2.3.20 — 1순위인 《영화 듄》 은 비역사(영화·SF 세계관)라 건너뛰고, 다음 새 영상(영조)을 고른다
        videos = yt.parse_feed(FEED)["videos"]
        res = yt.request_url("잘듣세", path=self.path, videos=videos)
        self.assertTrue(res["ok"])
        self.assertEqual(res["url"], "https://www.youtube.com/watch?v=R2wJD6wG_Y8")
        self.assertNotEqual(res["videoId"], "guI6c2VmfHI")

    def test_request_url_skips_used(self):
        videos = yt.parse_feed(FEED)["videos"]
        yt.mark_used(videos[0]["videoId"], "", path=self.path)
        res = yt.request_url("", "jaldeutse", path=self.path, videos=videos)
        self.assertTrue(res["ok"])
        self.assertEqual(res["videoId"], "R2wJD6wG_Y8")

    def test_request_url_all_used(self):
        videos = yt.parse_feed(FEED)["videos"]
        for v in videos:
            yt.mark_used(v["videoId"], "", path=self.path)
        res = yt.request_url("잘듣세", path=self.path, videos=videos)
        self.assertFalse(res["ok"])
        self.assertTrue(res["channel"])
        self.assertIn("모두 만들어", res["error"])

    def test_request_url_ignores_normal_topic(self):
        res = yt.request_url("경주 신라 로마 유리잔", path=self.path, videos=[])
        self.assertFalse(res["ok"])
        self.assertFalse(res["channel"])
        self.assertEqual(res["error"], "")

    def test_remote_command_carries_source(self):
        cmd = remote_mod.normalize({"id": "x1", "kind": "auto_batch", "topic": "잘듣세",
                                    "source": "jaldeutse", "count": 1, "approved": True})
        self.assertEqual(cmd["source"], "jaldeutse")
        req = remote_mod.build_request(cmd)
        self.assertEqual(req["source"], "jaldeutse")
        self.assertEqual(req["input"], "잘듣세")
        self.assertIn("잘듣세", remote_mod.command_label(cmd))
        # source 만 있는 명령도 이름이 보인다
        cmd2 = remote_mod.normalize({"id": "x2", "source": "jaldeutse", "approved": True})
        self.assertEqual(cmd2["source"], "jaldeutse")
        self.assertIn("채널", remote_mod.command_label(cmd2))

    def test_remote_source_default_empty(self):
        cmd = remote_mod.normalize({"id": "x3", "topic": "경주", "approved": True})
        self.assertEqual(cmd["source"], "")


# ------------------------------------------------------------------ 5. 잘듣세 목차(자막 없이)
class ChaptersTest(unittest.TestCase):
    def test_thin_description_chapters_keep_context(self):
        info = {"title": "🌒 한 번에 듣는 고구려 700년", "description":
                "🌙 오늘 이야기 요약\n고구려 700년을 한 번에\n\n🎬 타임라인\n00:00 | 프롤로그\n"
                "01:30 | 고구려의 시작, 주몽\n04:49 | 부러진 칼 한 조각\n09:11 | 다섯 부족의 연맹",
                "lengthSec": 3600, "segments": []}
        units = yt.build_units(info)
        self.assertGreaterEqual(len(units), 3)
        # 목차만 있는 설명 — 마디마다 제목 + 요약 + 다음 마디가 들어가 맥락이 남는다
        self.assertTrue(all(u["chars"] >= 20 for u in units))
        self.assertTrue(any("다음 마디" in u["text"] for u in units))
        self.assertIn("주몽", " ".join(u["text"] for u in units))

    def test_thin_units_survive_plan_parts(self):
        info = {"title": "고구려 700년", "description":
                "요약\n🎬 타임라인\n00:00 | 프롤로그\n01:30 | 주몽\n04:49 | 광개토대왕\n09:11 | 을지문덕",
                "lengthSec": 3600, "segments": []}
        parts = yt.plan_parts(yt.build_units(info), 1)
        self.assertEqual(len(parts), 1)
        self.assertTrue(parts[0]["text"].strip())
        self.assertGreaterEqual(parts[0]["chars"], 30)


# ------------------------------------------------------------------ 6. 장면 매핑
class SceneMapTest(unittest.TestCase):
    def _scene(self, **kw):
        base = {"no": 1, "heading": "장면", "keyword_ko": "조선", "keyword_en": "Joseon",
                "imagePromptEn": "a palace hall, bright daylight",
                "text": "1418년, 태종은 수강궁에서 명의 사신을 맞았습니다."}
        base.update(kw)
        return base

    def test_facts_year_region_objects(self):
        f = sm.scene_facts("기원전 44년, 로마의 원로원에서 카이사르가 칼에 찔렸습니다.")
        self.assertTrue(f["bc"])
        self.assertEqual(f["bc_year"], 44)
        self.assertEqual(f["region"], "rome")
        self.assertEqual(f["era"], "ancient")
        self.assertIn("원로원", f["places"])

    def test_one_char_words_do_not_match_inside_words(self):
        # '완성되었습니다' 의 '성', '화성' 의 '성' 을 장소로 오인하지 않는다
        f = sm.scene_facts("1796년, 정조는 수원 화성에서 편지를 읽었습니다.")
        self.assertNotIn("성벽", f["places"])
        self.assertIn("편지", f["objects"])

    def test_clean_scene_no_issue(self):
        s = self._scene(imagePromptEn="the year 1418 in Joseon Korea, a king greeting an "
                                      "envoy in a palace courtyard, bright daylight")
        chk = sm.check_scene(s)
        self.assertEqual(chk["issues"], [])

    def test_wrong_region_rewritten(self):
        s = self._scene(text="기원전 44년, 로마의 원로원에서 카이사르가 암살되었습니다.",
                        keyword_ko="로마", keyword_en="Roman senate",
                        imagePromptEn="the year 1960 in Korea, a Korean man in hanbok standing "
                                      "in a palace courtyard, bright daylight")
        chk = sm.check_scene(s)
        self.assertIn("region", chk["issues"])
        fixed, _ = sm.fix_scene(s, chk)
        p = fixed["imagePromptEn"].lower()
        self.assertNotIn("in hanbok", p)
        self.assertNotIn("korean man", p)          # 틀린 지역 형용사는 걷어 낸다
        self.assertIn("ancient rome", p)            # 로마 고증 문구로 바뀐다
        self.assertIn("1st century bc", p)          # 대사의 시대(기원전 44년)로 다시 박힌다
        self.assertIn("no hanbok", p)               # 새 금지 문구가 붙는다

    def test_wrong_year_rewritten(self):
        s = self._scene(text="1909년, 창경궁 마당에 동물원이 문을 열었습니다.",
                        imagePromptEn="the year 1418 in Joseon Korea, a palace courtyard, "
                                      "bright daylight")
        chk = sm.check_scene(s)
        self.assertIn("year", chk["issues"])
        fixed, _ = sm.fix_scene(s, chk)
        self.assertIn("the year 1909", fixed["imagePromptEn"])
        self.assertNotIn("1418", fixed["imagePromptEn"])

    def test_passport_portrait_becomes_wide_scene(self):
        s = self._scene(text="1909년, 창경궁 마당에 동물원이 문을 열었습니다.",
                        imagePromptEn="close-up portrait of a Korean man, looking directly at "
                                      "the camera, plain gradient background")
        chk = sm.check_scene(s)
        self.assertIn("portrait", chk["issues"])
        self.assertIn("abstract", chk["issues"])
        fixed, _ = sm.fix_scene(s, chk)
        low = fixed["imagePromptEn"].lower()
        self.assertNotIn("close-up portrait", low)
        self.assertIn("wide view", low)
        self.assertEqual(fixed["shot"], "wide establishing shot")

    def test_missing_object_added(self):
        s = self._scene(text="1796년, 정조는 편지를 읽었습니다. 장부에는 곡식이 적혀 있었습니다.",
                        imagePromptEn="the year 1796 in Joseon Korea, a king in a palace hall, "
                                      "bright daylight")
        chk = sm.check_scene(s)
        self.assertIn("object", chk["issues"])
        fixed, _ = sm.fix_scene(s, chk)
        low = fixed["imagePromptEn"].lower()
        self.assertIn("letter", low)
        self.assertIn("ledger", low)

    def test_keyword_rewritten_with_era_region(self):
        s = self._scene(text="기원전 44년, 로마의 원로원에서 카이사르가 암살되었습니다.",
                        keyword_ko="", keyword_en="")
        fixed, _ = sm.fix_scene(s)
        self.assertIn("로마", fixed["keyword_ko"])
        self.assertIn("Rome", fixed["keyword_en"])

    def test_search_query_has_year_and_place(self):
        s = self._scene(text="1909년, 창경궁 마당에 동물원이 문을 열었습니다.")
        fixed, _ = sm.fix_scene(s)
        self.assertIn("1909", fixed["searchQuery"])
        self.assertIn("Korea", fixed["searchQuery"])

    def test_prompt_is_capped(self):
        s = self._scene(text="1418년, 태종은 수강궁에서 명의 사신을 맞았습니다. " * 8,
                        imagePromptEn="a palace hall, " * 80)
        fixed, _ = sm.fix_scene(s)
        self.assertLessEqual(len(fixed["imagePromptEn"]), sm.PROMPT_MAX + 20)

    def test_enforce_counts_and_keeps_scene_no(self):
        scenes = [self._scene(no=3, imagePromptEn=""),
                  self._scene(no=4, imagePromptEn="the year 1418 in Joseon Korea, a palace hall, "
                                                  "bright daylight")]
        stats = sm.enforce(scenes)
        self.assertEqual(stats["scenes"], 2)
        self.assertEqual(stats["fixed"], 1)
        self.assertEqual(scenes[0]["no"], 3)
        self.assertIn("프롬프트", sm.map_text(stats))
        self.assertTrue(scenes[0]["imagePromptEn"])
        self.assertTrue(scenes[0]["camera"])

    def test_map_text_clean(self):
        scenes = [self._scene(imagePromptEn="the year 1418 in Joseon Korea, a palace hall, "
                                            "bright daylight")]
        stats = sm.enforce(scenes)
        self.assertEqual(stats["fixed"], 0)
        self.assertIn("모두 대사와", sm.map_text(stats))


# ------------------------------------------------------------------ 7. 카메라
class CameraTest(unittest.TestCase):
    def test_camera_by_scene_kind(self):
        self.assertEqual(sm.camera_for({"text": "정조는 편지를 읽었습니다."}), "pan_right")
        self.assertEqual(sm.camera_for({"text": "군대가 성벽을 향해 진격했습니다."}), "zoom_out")
        self.assertEqual(sm.camera_for({"text": "수강궁 마당은 조용했습니다."}), "pan_left")
        self.assertEqual(sm.camera_for({"text": "장군이 성문 앞에 섰습니다."}), "zoom_in")

    def test_video_uses_camera_hint(self):
        self.assertEqual(video_mod.camera_kind("pan_right", 0), 2)
        self.assertEqual(video_mod.camera_kind("zoom_out", 0), 1)
        self.assertEqual(video_mod.camera_kind("", 5), 5)
        a = video_mod._motion(0, 100, "pan_left")
        b = video_mod._motion(0, 100)
        self.assertNotEqual(a, b)

    def test_scene_graph_accepts_cams(self):
        inputs = [("image", "a.jpg"), ("image", "b.jpg")]
        text, last, total = video_mod._scene_graph(inputs, [3.0, 3.0], [0, 1],
                                                   cams={0: "pan_right", 1: "zoom_out"})
        self.assertIn("zoompan", text)
        self.assertTrue(str(last).startswith("x"))

    def test_server_passes_camera_into_scene_plan(self):
        self.assertIn('"camera": (scenes[i].get("camera")', SERVER)
        self.assertIn("cams=cams", read_text(os.path.join(ROOT, "engine", "video.py")))


# ------------------------------------------------------------------ 8. 화면·서버 배선
class WiringTest(unittest.TestCase):
    def test_screen_has_jaldeutse_button_and_chips(self):
        self.assertIn("🎙️ 잘듣세 스토리", HTML)
        self.assertIn('id="jdtChips"', HTML)
        self.assertIn("function loadJaldeutse(", HTML)
        self.assertIn("function jdtPick(", HTML)
        self.assertIn("/api/jaldeutse/videos", HTML)
        self.assertIn("oneClickTopic", HTML)
        # 큰 버튼은 여전히 하나뿐이다
        self.assertEqual(HTML.count('<button class="big hero-go"'), 1)

    def test_server_route_and_enforce(self):
        self.assertIn('"/api/jaldeutse/videos"', SERVER)
        self.assertIn("ytstory_mod.videos_with_state", SERVER)
        self.assertIn("scenemap_mod.enforce(scenes", SERVER)
        self.assertIn("ytstory_mod.mark_if_channel", SERVER)

    def test_server_channel_request_pick(self):
        self.assertIn("ytstory_mod.channel_request(given", SERVER)
        self.assertIn("ytstory_mod.request_url(given", SERVER)

    def test_plan_prompt_has_mapping_rules(self):
        src = read_text(os.path.join(ROOT, "engine", "script.py"))
        self.assertIn("[장면 매핑]", src)
        self.assertIn("증명사진", src)

    def test_search_query_used_by_photo_search(self):
        img = read_text(os.path.join(ROOT, "engine", "images.py"))
        arc = read_text(os.path.join(ROOT, "engine", "archive_photos.py"))
        self.assertIn('s.get("searchQuery")', img)
        self.assertIn('"searchQuery"', arc)

    def test_readme_mentions_v238(self):
        self.assertIn("v2.3.8", README)
        self.assertIn("잘듣세", README)


# ------------------------------------------------------------------ 9. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_238(self):
        # v2.3.9 — 버전이 올라가도 이 판의 기능은 그대로다(정확한 값은 최신 판 시험이 잠근다)
        self.assertGreaterEqual(tuple(int(x) for x in version_mod.VERSION.split(".")), (2, 3, 8))
        data = json.loads(read_text(os.path.join(ROOT, "version.json")))
        self.assertEqual(data["version"], version_mod.VERSION)
        self.assertIn(data["version"], data["zip"])


# ------------------------------------------------------------------ 10. 유튜브 연결 상태 한 곳에서 판정
class YouTubeStatusTest(unittest.TestCase):
    """성재님 2026-12-15 "유튜브 연결이 왜 둘 다 틀려?" — 세 곳이 같은 말을 하게."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hmy_")
        self.old_base = util_mod.BASE
        util_mod.BASE = self.tmp
        self.old_http = yt_mod._http
        yt_mod._reset_status_for_tests()

    def tearDown(self):
        yt_mod._http = self.old_http
        yt_mod._reset_status_for_tests()
        util_mod.BASE = self.old_base
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _token(self, **kw):
        tok = {"access_token": "a", "refresh_token": "r", "expires_at": time.time() + 3000,
               "scope": yt_mod.COMMENT_SCOPE, "channel": {"title": "역사채널"}}
        tok.update(kw)
        yt_mod.save_token(tok, "history")
        return tok

    def test_looks_expired(self):
        for msg in ("유튜브 연결이 만료되었습니다. 설정에서 계정을 다시 연결해 주세요.",
                    '{"error":"invalid_grant"}', "유튜브 로그인이 만료되었습니다.", "HTTP 401"):
            self.assertTrue(yt_mod.looks_expired(msg), msg)
        for msg in ("인터넷에 연결하지 못했습니다.", "업로드 한도를 넘었습니다.", ""):
            self.assertFalse(yt_mod.looks_expired(msg), msg)

    def _client(self):
        yt_mod.save_client(json.dumps({"installed": {
            "client_id": "cid.apps.googleusercontent.com", "client_secret": "sec",
            "project_id": "proj", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token"}}))

    def test_expired_token_is_reconnect_not_connected(self):
        self._client()
        self._token()
        self.assertEqual(yt_mod.status("history", verify_net=True)["state"], "ok")

        def fake_http(method, url, data=None, headers=None, timeout=120):
            if "token" in url:
                return 400, {}, b'{"error":"invalid_grant","error_description":"Token has been expired or revoked."}'
            return 200, {}, b'{"items":[]}'

        yt_mod._http = fake_http
        yt_mod._reset_status_for_tests()
        st = yt_mod.status("history", verify_net=True)
        self.assertEqual(st["state"], "expired")
        self.assertFalse(st["connected"])
        self.assertTrue(st["needsReconnect"])
        self.assertIn("만료", st["reason"])
        self.assertFalse(yt_mod.is_connected("history"))

    def test_network_error_does_not_fake_expiry(self):
        self._token()

        def fail(*a, **kw):
            raise yt_mod.YouTubeError("인터넷에 연결하지 못했습니다. (timed out)")

        yt_mod._http = fail
        st = yt_mod.status("history", verify_net=True)
        self.assertIsNone(st["tokenValid"])       # 판정 보류
        self.assertNotEqual(st["state"], "expired")
        self.assertTrue(st["connected"])

    def test_missing_comment_scope_needs_reconnect(self):
        self._token(scope="https://www.googleapis.com/auth/youtube.upload")
        st = yt_mod.status("history")
        self.assertEqual(st["state"], "comment")
        self.assertTrue(st["needsReconnect"])
        self.assertFalse(st["canComment"])
        self.assertIn("force-ssl", st["reason"])
        self.assertTrue(st["connected"])           # 업로드는 가능하지만 화면은 재연결을 말한다

    def test_ok_state(self):
        self._token()
        st = yt_mod.status("history")
        self.assertEqual(st["state"], "ok")
        self.assertFalse(st["needsReconnect"])
        self.assertTrue(st["connected"])
        self.assertTrue(st["canComment"])

    def test_no_token_is_none_not_expired(self):
        st = yt_mod.status("history")
        self.assertEqual(st["state"], "none")
        self.assertFalse(st["connected"])
        self.assertFalse(st["needsReconnect"])

    def test_save_token_clears_old_verdict(self):
        self._token()
        yt_mod.note_status("history", False, "만료")
        self.assertTrue(yt_mod.status("history")["needsReconnect"])
        self._token()                               # 다시 연결 → 판정 초기화
        self.assertFalse(yt_mod.status("history")["needsReconnect"])

    def test_status_without_network_default(self):
        self._token()

        def boom(*a, **kw):
            raise AssertionError("status() 기본값은 네트워크를 타면 안 된다")

        yt_mod._http = boom
        st = yt_mod.status("history")
        self.assertEqual(st["state"], "ok")

    def test_upload_failure_marks_reconnect(self):
        self._token()

        def uploader(*a, **kw):
            raise yt_mod.YouTubeError("유튜브 로그인이 만료되었습니다. 설정에서 계정을 다시 연결해 주세요.")

        result = {"title": "제목", "video": "본편.mp4", "folder": self.tmp, "mode": "history"}
        with open(os.path.join(self.tmp, "본편.mp4"), "wb") as f:
            f.write(b"x")
        with self.assertRaises(Exception):
            auto_mod.upload_episode(result, "unlisted", log=lambda *_: None,
                                    uploader=uploader, comment=False)
        st = yt_mod.status("history")
        self.assertTrue(st["needsReconnect"])
        self.assertIn("만료", st["reason"])

    def test_screen_shows_reconnect_everywhere(self):
        self.assertIn("유튜브 재연결 필요", HTML)
        self.assertIn("refreshYtStatus", HTML)
        self.assertIn("&verify=1", HTML)
        self.assertIn("const st = yt.state", HTML)
        self.assertIn("needsReconnect", HTML)
        self.assertIn("verify_net=check", SERVER)
        self.assertIn("needsReconnect", SERVER)
        self.assertIn("note_status(mode, False, str(ex))", read_text(
            os.path.join(ROOT, "engine", "auto.py")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
