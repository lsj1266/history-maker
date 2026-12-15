# -*- coding: utf-8 -*-
"""v2.3.5 — 유튜브 역사 낭독 영상을 스토리 자료로 받아 새 다큐로 재창작하는 회귀 시험.

성재님 지시
  "유튜브에 낭독되는 세계사 같은 거 기반으로 스토리를 만드는 건 어때? 자료로"
  "낭독은 쭉 이어지지만 그걸 스토리별로 잘라와서 대사로 넣고 만들면 되잖아"

시험 범위
 · 주소 감지(watch·youtu.be·shorts·live·embed) — 첫 화면 버튼은 늘리지 않고 입력칸 하나로
 · 시청 페이지 읽기(ytInitialPlayerResponse + 봇 확인 때의 ytInitialData)
 · 자막(json3 · XML · srv3 · vtt) 파싱과 한국어 우선 순서
 · 긴 낭독 → 챕터·전환 지점에서 '완결된 스토리 마디'로 자르기
 · 1편=핵심 마디 / 여러 편=겹치지 않는 1부·2부·3부 시리즈
 · 프롬프트 주입([참고 유튜브 스토리 자료 — 채널 · 제목])과 재창작 규칙
 · 화면(index.html) `ch is not defined` 재발 방지

    python -m unittest tests.test_v235 -v
"""
import io
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import sources as src_mod        # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import ytstory as yt             # noqa: E402

HTML = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
SERVER = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()


def read_text(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ 시험용 자료
WORDS = ("로마 전쟁 황제 원로원 카이사르 갈리아 반란 조약 함대 보병 146년 배신 처형 즉위 "
         "제국 왕조 멸망 개혁 독립 기원전 49년 원정대 성벽").split()


def make_segments(total=4800.0, step=4.0, gap_at=(), seed=7):
    """자막 문장 목록 — gap_at 시각 앞에 2.5초 쉼을 넣어 '이야기 전환'을 만든다."""
    segs, t, i = [], 0.0, 0
    while t < total:
        body = " ".join(WORDS[(i * 3 + k) % len(WORDS)] for k in range(10)) + "."
        segs.append({"start": t, "dur": step, "text": body})
        t += step
        i += 1
        if any(abs(t - g) < 0.01 for g in gap_at):
            t += 2.5
    return segs


def chapters(*pairs):
    return [{"t": t, "label": lab} for t, lab in pairs]


def json3(segs):
    return json.dumps({"events": [
        {"tStartMs": int(s["start"] * 1000), "dDurationMs": int(s["dur"] * 1000),
         "segs": [{"utf8": s["text"]}]} for s in segs]}, ensure_ascii=False)


def xml_captions(segs):
    body = "".join('<text start="%s" dur="%s">%s</text>' % (s["start"], s["dur"], s["text"])
                   for s in segs)
    return '<?xml version="1.0" encoding="utf-8"?><transcript>%s</transcript>' % body


def markers(rows):
    return {"engagementPanels": [{"engagementPanelSectionListRenderer": {"content": {
        "macroMarkersListRenderer": {"contents": [
            {"macroMarkersListItemRenderer": {"title": {"simpleText": lab},
                                              "timeDescription": {"simpleText": ts}}}
            for ts, lab in rows]}}}}]}


def page_html(title="잠들기 전, 세계사 | 로마 제국의 탄생과 몰락", channel="그 남자의 목소리",
              desc="", length=4800, tracks=(), blocked=False, chapter_rows=(), body_text=""):
    pr = {"playabilityStatus": {"status": "LOGIN_REQUIRED" if blocked else "OK"}}
    if not blocked:
        pr["videoDetails"] = {"title": title, "author": channel, "shortDescription": desc,
                              "lengthSeconds": length}
        pr["captions"] = {"playerCaptionsTracklistRenderer": {
            "captionTracks": [dict(t) for t in tracks]}}
    data = {"contents": {"twoColumnWatchNextResults": {"results": {"results": {"contents": [
        {"videoSecondaryInfoRenderer": {
            "attributedDescription": {"content": desc},
            "owner": {"videoOwnerRenderer": {"title": {"runs": [{"text": channel}]}}}}},
        {"videoPrimaryInfoRenderer": {"title": {"runs": [{"text": title}]}}},
        {"shelf": {"body": body_text}},
    ]}}}}}
    if chapter_rows:
        data["engagementPanels"] = markers(chapter_rows)["engagementPanels"]
    return ("<html><script>var ytInitialPlayerResponse = %s;</script>"
            "<script>var ytInitialData = %s;</script></html>"
            % (json.dumps(pr, ensure_ascii=False), json.dumps(data, ensure_ascii=False)))


def opener(routes):
    """URL 조각 → 응답(문자열/바이트/예외) 대역."""
    def op(url, data=None, headers=None):
        for key, val in routes:
            if key in url:
                if isinstance(val, Exception):
                    raise val
                return val.encode("utf-8") if isinstance(val, str) else val
        raise OSError("no route: " + url)
    return op


# ------------------------------------------------------------------ 1. 주소
class UrlTest(unittest.TestCase):
    def test_video_id_forms(self):
        cases = {
            "https://www.youtube.com/watch?v=2rrdVI_VRao": "2rrdVI_VRao",
            "https://www.youtube.com/watch?v=2rrdVI_VRao&t=64s&list=PL1": "2rrdVI_VRao",
            "https://youtu.be/WHHrPjxynU8?si=u6X9Yh8m2wtLtp6X": "WHHrPjxynU8",
            "https://www.youtube.com/shorts/abcdefghijk": "abcdefghijk",
            "https://m.youtube.com/watch?v=abcdefghijk": "abcdefghijk",
            "https://www.youtube.com/live/zyxwvutsrqp": "zyxwvutsrqp",
            "https://www.youtube.com/embed/zyxwvutsrqp": "zyxwvutsrqp",
            "youtube.com/watch?v=2rrdVI_VRao": "2rrdVI_VRao",
        }
        for url, vid in cases.items():
            self.assertEqual(yt.video_id(url), vid, url)
            self.assertTrue(yt.is_youtube_url(url), url)

    def test_not_youtube(self):
        for text in ("https://namu.wiki/w/창경궁", "https://news.example.com/a/1",
                     "경주 신라 로마 유리잔", "history2024", ""):
            self.assertFalse(yt.is_youtube_url(text), text)

    def test_split_input_kind_youtube(self):
        info = src_mod.split_input("https://www.youtube.com/watch?v=2rrdVI_VRao")
        self.assertEqual(info["kind"], "youtube")
        self.assertEqual(info["videoId"], "2rrdVI_VRao")
        # 유튜브는 기사 스크래퍼로 보내지 않는다
        self.assertFalse(src_mod.is_article_url("https://youtu.be/WHHrPjxynU8"))
        self.assertTrue(src_mod.is_article_url("https://news.example.com/a/1"))


# ------------------------------------------------------------------ 2. 목차·페이지
class ChaptersTest(unittest.TestCase):
    DESC = ("☑️ 쿠팡 파트너스 활동\n#세계사 #수면오디오북\n\n👇🏻 오프닝 건너뛰기(목차)👇🏻\n"
            "📚 잠들기 전, 세계사 : 로마제국의 흥망\n"
            "01:04 프롤로그\n02:14 1장 늑대의 젖\n05:11 공화국이라는 실험\n"
            "1:13:26 30장 마지막\nhttps://link.coupang.com/a/x")

    def test_chapters_from_description(self):
        ch = yt.chapters_from_description(self.DESC)
        self.assertEqual([c["t"] for c in ch], [64, 134, 311, 4406])
        self.assertEqual(ch[1]["label"], "1장 늑대의 젖")
        self.assertEqual(yt.ts_seconds("1:13:26"), 4406)

    def test_needs_two_and_ignores_backwards(self):
        self.assertEqual(yt.chapters_from_description("00:00 하나뿐"), [])
        ch = yt.chapters_from_description("00:00 시작\n05:00 다음\n00:30 엉뚱한 줄")
        self.assertEqual([c["t"] for c in ch], [0, 300])

    def test_chapters_from_markers(self):
        data = markers([("0:00", "프롤로그"), ("1:04", "1장 늑대의 젖"), ("2:14", "공화국")])
        ch = yt.chapters_from_markers(data)
        self.assertEqual([c["t"] for c in ch], [0, 64, 134])
        self.assertEqual(ch[1]["label"], "1장 늑대의 젖")

    def test_info_from_html_player(self):
        tracks = [{"languageCode": "ko", "baseUrl": "https://tt/ko?x=1"},
                  {"languageCode": "ko", "kind": "asr", "baseUrl": "https://tt/ako?x=1"}]
        info = yt.info_from_html(page_html(desc=self.DESC, tracks=tracks), "2rrdVI_VRao")
        self.assertEqual(info["title"], "잠들기 전, 세계사 | 로마 제국의 탄생과 몰락")
        self.assertEqual(info["channel"], "그 남자의 목소리")
        self.assertEqual(info["lengthSec"], 4800)
        self.assertTrue(info["playable"])
        self.assertEqual(len(info["tracks"]), 2)
        self.assertEqual(info["chapters"][1]["label"], "1장 늑대의 젖")

    def test_info_from_html_when_player_blocked(self):
        """유튜브가 봇으로 보고 플레이어를 막아도 제목·설명·목차는 페이지에서 읽는다."""
        html = page_html(desc=self.DESC, blocked=True,
                         chapter_rows=[("0:00", "프롤로그"), ("1:04", "1장 늑대의 젖")])
        info = yt.info_from_html(html, "2rrdVI_VRao")
        self.assertFalse(info["playable"])
        self.assertIn("로마 제국의 탄생", info["title"])
        self.assertEqual(info["channel"], "그 남자의 목소리")
        self.assertEqual([c["t"] for c in info["chapters"]], [0, 64])


# ------------------------------------------------------------------ 3. 자막 파싱
class TranscriptParseTest(unittest.TestCase):
    SEGS = [{"start": 0.0, "dur": 4.0, "text": "로마는 공화국이었습니다."},
            {"start": 4.0, "dur": 4.0, "text": "그런데 장군 하나가 강을 건넜습니다."}]

    def test_parse_json3(self):
        segs = yt.parse_json3(json3(self.SEGS))
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[1]["start"], 4.0)
        self.assertIn("강을 건넜습니다", segs[1]["text"])

    def test_parse_json3_broken(self):
        self.assertEqual(yt.parse_json3("not json"), [])
        self.assertEqual(yt.parse_json3(""), [])

    def test_parse_timedtext_xml_srv1(self):
        segs = yt.parse_timedtext_xml(xml_captions(self.SEGS))
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[0]["text"], "로마는 공화국이었습니다.")

    def test_parse_timedtext_xml_srv3(self):
        xml = ('<timedtext><body><p t="0" d="4000">로마는 공화국이었습니다.</p>'
               '<p t="4000" d="4000">그런데 장군이 강을 건넜습니다.</p></body></timedtext>')
        segs = yt.parse_timedtext_xml(xml)
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[1]["start"], 4.0)

    def test_parse_vtt(self):
        vtt = ("WEBVTT\n\n00:00:00.000 --> 00:00:04.000\n로마는 공화국이었습니다.\n\n"
               "00:00:04.000 --> 00:00:08.000\n그런데 장군이 강을 건넜습니다.\n")
        segs = yt.parse_vtt(vtt)
        self.assertEqual(len(segs), 2)
        self.assertIn("공화국", segs[0]["text"])

    def test_rolling_duplicates_cleaned(self):
        segs = yt._clean_segments([
            {"start": 0, "dur": 2, "text": "로마는 공화국이었습니다"},
            {"start": 2, "dur": 2, "text": "로마는 공화국이었습니다. 그런데"},
            {"start": 4, "dur": 2, "text": "로마는 공화국이었습니다. 그런데 장군이"},
            {"start": 6, "dur": 2, "text": ""},
        ])
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0]["text"], "로마는 공화국이었습니다. 그런데 장군이")

    def test_korean_manual_then_auto_then_english(self):
        tracks = [{"lang": "ja", "url": "j"}, {"lang": "en", "url": "e"},
                  {"lang": "ko", "kind": "asr", "url": "a.ko"},
                  {"lang": "ko", "kind": "", "url": "ko"}]
        self.assertEqual([t["url"] for t in yt.order_tracks(tracks)], ["ko", "a.ko", "e", "j"])

    def test_fetch_track_falls_back_to_xml(self):
        """json3 가 빈 응답이면 XML 로 내려받아 읽는다."""
        routes = [("tt/ko&fmt=json3", b""), ("tt/ko", xml_captions(self.SEGS))]
        segs = yt.fetch_track({"lang": "ko", "url": "https://tt/ko"}, log=lambda *_: None,
                              opener=opener(routes))
        self.assertEqual(len(segs), 2)
        self.assertIn("건넜습니다", yt.join_segments(segs))


# ------------------------------------------------------------------ 4. 스토리 마디 자르기
class SegmentTest(unittest.TestCase):
    LABELS = ["프롤로그", "1장 늑대의 젖", "공화국이라는 실험", "한니발", "루비콘"]

    def _chs(self, step=240):
        return chapters(*[(i * step, self.LABELS[i]) for i in range(len(self.LABELS))])

    def test_units_follow_chapters(self):
        segs = make_segments(total=1200)
        units = yt.segment_stories(segs, self._chs())
        self.assertGreaterEqual(len(units), 4)
        self.assertEqual(units[1]["title"], "1장 늑대의 젖")
        self.assertEqual(units[0]["start"], 0)
        for a, b in zip(units, units[1:]):
            self.assertEqual(a["end"], b["start"])          # 틈·겹침 없음
        self.assertGreater(units[1]["chars"], 100)

    def test_short_intro_merged(self):
        """30초짜리 프롤로그 조각은 다음 마디에 붙는다."""
        segs = make_segments(total=900, step=3.0)
        chs = chapters((0, "프롤로그"), (30, "1장 늑대의 젖"), (330, "공화국"))
        units = yt.segment_stories(segs, chs)
        self.assertNotIn("프롤로그", [u["title"] for u in units])
        self.assertEqual(units[0]["start"], 0)
        self.assertGreater(units[0]["sec"], 100)

    def test_long_chapter_split_by_transcript(self):
        segs = make_segments(total=3600, gap_at=(600, 1200, 1800, 2400, 3000))
        units = yt.segment_stories(segs, chapters((0, "긴 장"), (3600, "끝")))
        self.assertGreaterEqual(len(units), 4)
        self.assertTrue(all(u["sec"] <= 700 for u in units), [u["sec"] for u in units])

    def test_without_chapters_target_length(self):
        segs = make_segments(total=1800, gap_at=(300, 600, 900, 1200, 1500))
        units = yt.segment_stories(segs, [])
        self.assertGreaterEqual(len(units), 3)
        self.assertEqual(units[0]["start"], 0)
        self.assertTrue(all(120 <= u["sec"] <= 620 for u in units), [u["sec"] for u in units])

    def test_max_units_limits(self):
        segs = make_segments(total=7200, gap_at=tuple(range(120, 7200, 120)))
        units = yt.segment_stories(segs, [])
        self.assertLessEqual(len(units), yt.MAX_UNITS)

    def test_titles_and_scores(self):
        segs = make_segments(total=600)
        units = yt.segment_stories(segs, [])
        self.assertTrue(all(u["title"] for u in units))
        self.assertTrue(all(u["score"] > 0 for u in units))

    def test_no_segments(self):
        self.assertEqual(yt.segment_stories([], self._chs()), [])


# ------------------------------------------------------------------ 5. 편수 배분
class PartsTest(unittest.TestCase):
    def _units(self):
        return [
            {"no": 1, "start": 0, "end": 300, "sec": 300, "title": "프롤로그",
             "chaptered": True, "text": "가" * 900, "chars": 900, "score": 10.0},
            {"no": 2, "start": 300, "end": 600, "sec": 300, "title": "1장 늑대의 젖",
             "chaptered": True, "text": "나" * 900, "chars": 900, "score": 30.0},
            {"no": 3, "start": 600, "end": 900, "sec": 300, "title": "루비콘",
             "chaptered": True, "text": "다" * 900, "chars": 900, "score": 90.0},
            {"no": 4, "start": 900, "end": 1200, "sec": 300, "title": "아우구스투스",
             "chaptered": True, "text": "라" * 900, "chars": 900, "score": 20.0},
        ]

    def test_single_part_takes_core_not_first(self):
        parts = yt.plan_parts(self._units(), 1)
        self.assertEqual(len(parts), 1)
        self.assertEqual(parts[0]["title"], "루비콘")
        self.assertEqual(parts[0]["units"], [3])

    def test_series_is_ordered_and_does_not_overlap(self):
        parts = yt.plan_parts(self._units(), 3)
        self.assertEqual(len(parts), 3)
        self.assertEqual([p["title"].split(" · ")[0] for p in parts], ["1부", "2부", "3부"])
        for a, b in zip(parts, parts[1:]):
            self.assertLessEqual(a["end"], b["start"])
        self.assertEqual(sorted(sum([p["units"] for p in parts], [])), [1, 2, 3, 4])
        self.assertNotEqual(parts[0]["text"], parts[1]["text"])

    def test_two_parts_split_units(self):
        parts = yt.plan_parts(self._units(), 2)
        self.assertEqual(len(parts), 2)
        self.assertEqual(sorted(sum([p["units"] for p in parts], [])), [1, 2, 3, 4])

    def test_more_parts_than_units(self):
        parts = yt.plan_parts(self._units()[:2], 4)
        self.assertEqual(len(parts), 4)
        texts = [p["text"] for p in parts]
        self.assertTrue(all(t.strip() for t in texts))
        self.assertGreater(len(set(texts)), 1)

    def test_empty(self):
        self.assertEqual(yt.plan_parts([], 3), [])

    def test_part_topic_prefers_chapter(self):
        prep = {"title": "잠들기 전, 세계사 | 로마 제국의 탄생과 몰락"}
        self.assertEqual(yt.part_topic(prep, {"partTitle": "1장 늑대의 젖", "chaptered": True}),
                         "늑대의 젖")
        generic = yt.part_topic(prep, {"partTitle": "프롤로그", "chaptered": True})
        self.assertIn("로마", generic)


# ------------------------------------------------------------------ 6. 프롬프트
class PromptTest(unittest.TestCase):
    INFO = {"title": "잠들기 전, 세계사 | 로마 제국의 탄생과 몰락", "channel": "그 남자의 목소리",
            "url": "https://www.youtube.com/watch?v=2rrdVI_VRao", "lengthSec": 4800,
            "description": "00:00 프롤로그\n01:04 1장 늑대의 젖",
            "chapters": [{"t": 0, "label": "프롤로그"}, {"t": 64, "label": "1장 늑대의 젖"}],
            "source": "transcript", "segments": []}
    PART = {"no": 2, "count": 5, "partTitle": "1장 늑대의 젖", "title": "2부 · 1장 늑대의 젖",
            "start": 64, "end": 311, "text": "늑대가 아이를 키웠다는 이야기입니다. " * 40, "chars": 800}

    def test_header_shape(self):
        block = yt.facts_block(self.INFO, self.PART)
        self.assertTrue(block.startswith("[참고 유튜브 스토리 자료 — 그 남자의 목소리 · "
                                         "잠들기 전, 세계사 | 로마 제국의 탄생과 몰락]"))
        self.assertIn("이번 편이 다룰 스토리 마디: 2/5 — '1장 늑대의 젖' (1:04~5:11)", block)
        self.assertIn("문장을 그대로 쓰지 말고", block)
        self.assertIn("[영상 전체 목차]", block)

    def test_no_transcript_notice(self):
        info = dict(self.INFO, source="description", segments=[])
        block = yt.facts_block(info, self.PART)
        self.assertIn("자막을 받지 못해", block)
        self.assertIn("공공 사료", block)

    def test_rewrite_rules(self):
        rules = yt.rewrite_rules(self.INFO, self.PART)
        self.assertIn("[유튜브 스토리 자료 재창작", rules)
        self.assertIn("한 문장도 옮겨 적지 않는다", rules)
        self.assertIn("연도 고증", rules)
        self.assertIn("이번 편은 위 영상의 스토리 마디 2/5", rules)

    def test_condense_keeps_head_middle_tail(self):
        text = " ".join("문장%d입니다." % i for i in range(400))
        out = yt.condense(text, 1200)
        self.assertLessEqual(len(out), 1500)
        self.assertIn("문장0입니다", out)
        self.assertIn("문장399입니다", out)
        self.assertEqual(out.count(" … "), 2)
        self.assertGreater(len(yt.condense("짧은 글", 1200)), 0)

    def test_source_page(self):
        page = yt.source_page({"title": "로마 제국", "channel": "그 남자의 목소리",
                               "url": "https://www.youtube.com/watch?v=2rrdVI_VRao"},
                              {"partTitle": "1장 늑대의 젖"})
        self.assertEqual(page["site"], "유튜브 · 그 남자의 목소리")
        self.assertIn("1장 늑대의 젖", page["title"])
        self.assertIn("watch?v=2rrdVI_VRao", page["url"])


# ------------------------------------------------------------------ 7. 한 영상 준비(오프라인 대역)
class PrepareTest(unittest.TestCase):
    SEGS = [{"start": i * 4.0, "dur": 4.0,
             "text": "%s %s." % (WORDS[i % len(WORDS)], WORDS[(i * 5) % len(WORDS)])}
            for i in range(600)]                      # 40분

    def _routes(self, tracks, chapters_rows=(), blocked=False):
        return [("youtube.com/watch", page_html(desc="00:00 프롤로그\n01:04 1장 늑대의 젖",
                                                tracks=tracks, blocked=blocked,
                                                chapter_rows=chapters_rows)),
                ("tt/ko", json3(self.SEGS))]

    def test_transcript_pipeline(self):
        tracks = [{"languageCode": "ko", "baseUrl": "https://tt/ko?x=1"}]
        prep = yt.prepare("https://www.youtube.com/watch?v=2rrdVI_VRao", count=1,
                          log=lambda *_: None, opener=opener(self._routes(tracks)),
                          use_cache=False)
        self.assertTrue(prep["ok"])
        self.assertEqual(prep["source"], "transcript")
        self.assertGreater(len(prep["units"]), 2)
        self.assertEqual(len(prep["parts"]), 1)
        self.assertGreater(prep["parts"][0]["chars"], 200)
        self.assertIn("낭독문", yt.facts_block(prep, prep["parts"][0]))

    def test_series_parts(self):
        tracks = [{"languageCode": "ko", "kind": "asr", "baseUrl": "https://tt/ko?x=1"}]
        prep = yt.prepare("https://youtu.be/2rrdVI_VRao", count=3, log=lambda *_: None,
                          opener=opener(self._routes(tracks)), use_cache=False)
        self.assertEqual(len(prep["parts"]), 3)
        self.assertEqual([p["no"] for p in prep["parts"]], [1, 2, 3])
        for a, b in zip(prep["parts"], prep["parts"][1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_without_captions_still_works(self):
        """자막이 막혀도 제목·설명·목차로 마디를 만들고 멈추지 않는다."""
        logs = []
        prep = yt.prepare("https://www.youtube.com/watch?v=2rrdVI_VRao", count=1,
                          log=lambda m: logs.append(str(m)),
                          opener=opener(self._routes([], blocked=True)), use_cache=False)
        self.assertTrue(prep["ok"])
        self.assertEqual(prep["source"], "description")
        self.assertTrue(prep["parts"])
        self.assertIn("자막", " ".join(logs))
        block = yt.facts_block(prep, prep["parts"][0])
        self.assertIn("자막을 받지 못해", block)

    def test_bad_url(self):
        bad = yt.prepare("https://namu.wiki/w/창경궁", count=1, log=lambda *_: None,
                         use_cache=False)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["parts"], [])

    def test_unreachable_page_does_not_raise(self):
        prep = yt.prepare("https://www.youtube.com/watch?v=2rrdVI_VRao", count=1,
                          log=lambda *_: None,
                          opener=opener([("youtube.com/watch", OSError("망")),
                                         ("oembed", OSError("망"))]), use_cache=False)
        self.assertFalse(prep["ok"])


# ------------------------------------------------------------------ 8. 프로그램에 붙었는가
class WiringTest(unittest.TestCase):
    def test_server_uses_ytstory_before_collect(self):
        self.assertIn("from engine import ytstory as ytstory_mod", SERVER)
        self.assertIn("if ytstory_mod.is_youtube_url(job.input):", SERVER)
        self.assertLess(SERVER.index("ytstory_mod.prepare(job.input"),
                        SERVER.index("data = collect_for_job(job.input"))
        self.assertIn("ytstory_mod.facts_block(yt_prep, yt_part)", SERVER)
        self.assertIn("ytstory_mod.rewrite_rules(yt_prep, yt_part)", SERVER)
        self.assertIn('data["pages"] = yt_pages +', SERVER)

    def test_batch_shares_story_parts(self):
        self.assertIn("ytstory_mod.prepare(given, count=count", SERVER)
        self.assertIn('job.base["ytPart"] = int(ep.get("ytPart") or 0)', SERVER)
        self.assertIn('"ytPart": int(t.get("ytPart") or 0)', SERVER)

    def test_article_scraper_skips_youtube(self):
        src = read_text(os.path.join(ROOT, "engine", "sources.py"))
        self.assertIn('"kind": "youtube"', src)
        self.assertIn('if info.get("kind") == "youtube":', src)

    def test_screen_has_no_extra_button_and_new_placeholder(self):
        self.assertIn("주제 한 줄 또는 기사·유튜브 URL", HTML)
        self.assertIn("유튜브 낭독 영상 주소", HTML)
        self.assertNotIn("유튜브로 만들기", HTML)          # 버튼을 늘리지 않는다
        self.assertEqual(HTML.count("<button class=\"big hero-go\""), 1)

    def test_ch_is_not_defined_regression(self):
        """renderYt 의 ch 는 함수 맨 위에서 한 번만 선언한다(블록 안 선언 → ReferenceError)."""
        body = HTML[HTML.index("function renderYt(yt){"):]
        body = body[:body.index("function saveYtClient")]
        first_ch = body.index("const ch = (yt.channel && yt.channel.title) || '';")
        first_use_block = body.index("if(!yt.mode || yt.mode === currentMode()){")
        self.assertLess(first_ch, first_use_block)
        self.assertEqual(body.count("const ch = "), 1)
        self.assertIn("isYtUrl", HTML)


# ------------------------------------------------------------------ 9. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_235(self):
        # 현재 버전의 정확한 값은 그 판의 시험 파일(tests/test_v236.py)이 확인한다.
        nums = tuple(int(x) for x in version_mod.VERSION.split(".")[:3])
        self.assertGreaterEqual(nums, (2, 3, 5))
        data = json.loads(read_text(os.path.join(ROOT, "version.json")))
        self.assertEqual(data["version"], version_mod.VERSION)   # 두 값은 항상 같아야 한다
        self.assertIn(data["version"], data["zip"])


if __name__ == "__main__":
    unittest.main()
