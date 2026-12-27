# -*- coding: utf-8 -*-
"""v2.3.57 — 💰 수익화 완전체 13종 기능 탑재.

성재님 2026-12-27 — `"전부 기능에넣어"` · `"다집어놔"` · `"기능넣어"` · `"영상창고 기능에 다넣어"`.
  ① 채널별 포맷 자동 고정 (알고보면 TV=curiosity · 머니체크 TV=moneycheck)
  ② AI 자동 댓글 답글 (engine/comment_reply.py · 무료 Gemini 0원 · 랜덤 지연 · 악플/광고 스킵 · ON/OFF)
  ③ 쇼츠 → 본편 유입 멘트 고정 + 관련 동영상 연결 체크
  ④ 첫 15초 이탈 방지 게이트 (질문 + 반전 훅 + 대표 단면·핵심 컷)
  ⑤ 제목·썸네일 A/B 후보 3세트 자동 생성
  ⑥ 유료 그림 편당 예산 상한 가드 (기본 2,000원 초과 하드 차단)
  ⑦ 주간 성적표 → 잘 터진 주제 자동 복제 (조회수·시청지속시간 상위 가산점 + notes/JSON)
  ⑧ 황금 시간대 자동 예약 공개 옵션 (새벽 완성 → 18:30~20:00 · 기본 ON)
  ⑨ 유튜브 표준 음량 -14 LUFS 자동 맞춤 (engine/audio_norm.py · loudnorm 안전 래퍼)
  ⑩ 저비용 벤치마킹(주간 1~10등) + 전개 구조 자동 로테이션 + 주제 큐
  ⑪ 채널별 재생목록 자동 분류 (일상·도시 원리 / 생활 금융 · 권한 없으면 안전 skip)
  ⑫ 챕터 타임스탬프 자동 삽입 (설명란 00:00~)
  ⑬ 고단가 RPM 키워드 우선 점수제 (머니체크 TV)

    python -m unittest tests.test_v2357 -v
"""
import hashlib
import importlib.util
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import audio_norm as an          # noqa: E402
from engine import auto as auto_mod          # noqa: E402
from engine import channels as ch_mod        # noqa: E402
from engine import comment_reply as cr       # noqa: E402
from engine import curiosity as cu           # noqa: E402
from engine import formats as fm             # noqa: E402
from engine import health as hm              # noqa: E402
from engine import monetization as mon       # noqa: E402
from engine import quality_guard as qg       # noqa: E402
from engine import share as share_mod        # noqa: E402
from engine import shorts as shorts_mod      # noqa: E402
from engine import topic_queue as tq         # noqa: E402
from engine import updater as updater_mod    # noqa: E402
from engine import util as util_mod          # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import video as video_mod        # noqa: E402
from engine import vision_qa as vqa          # noqa: E402
from engine import youtube_upload as yt      # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
GOOD_TEXT = (
    "매일 타는 아파트 15층 엘리베이터, 만약 케이블이 몽땅 끊어지면 바닥으로 그대로 곤두박질칠까요? "
    "상부 도르래에는 굵기 12mm 특수 강철 와이어 로프가 무려 8가닥이나 팽팽하게 분산 배치되어 있거든요. "
    "그래서 이게 왜 안전하냐면요, 8가닥 중 단 한 가닥만 남아도 전체 무게를 거뜬히 지탱하기 때문입니다."
)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2357", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)
    return path


def _picture(path, w=1280, h=720, seed=0):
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


# ================================================================ ① 버전 · 문서 · 배선
class VersionWiringTest(unittest.TestCase):
    def test_version_is_2357_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 57))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2357_and_modules(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.57 자세히", readme)
        for w in ("comment_reply", "audio_norm", "topic_queue", "first15", "ab_sets",
                  "paidExplainBudgetWon", "golden_publish_slot", "loudnorm", "rpm_score",
                  "vision_qa", "selfQaPass"):
            self.assertIn(w, readme, w)

    def test_static_compile_and_server_wiring(self):
        for name in ("engine/comment_reply.py", "engine/audio_norm.py", "engine/topic_queue.py",
                     "engine/vision_qa.py",
                     "engine/formats.py", "engine/monetization.py", "engine/quality_guard.py",
                     "engine/youtube_upload.py", "engine/auto.py", "engine/curiosity.py",
                     "engine/health.py", "engine/video.py", "engine/share.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        srv = _read("서버.py")
        for w in ("formats_mod.lock_for_channel", "comment_reply_mod.process_video",
                  "audio_norm_mod", "topic_queue_mod.take_next", "topic_queue_mod.boost_topics",
                  "quality_guard_mod.first15_report", "mon_mod.ab_sets",
                  "mon_mod.ensure_chapter_block", "yt_mod.auto_playlist_video",
                  "formats_mod.rpm_rank",
                  "topic_queue_mod.structure_rule", "shorts_mod.END_LINE_FIXED",
                  "/api/comments/reply", "_after_upload_hooks",
                  "vision_qa_mod.qa_episode", "selfQaPass", "자체 검수"):
            self.assertTrue(w in srv, w)
        self.assertIn("paid_explain_plan(settings)", _read("engine/health.py"))
        self.assertIn("def qa_episode(", _read("engine/vision_qa.py"))
        for modname, words in (
                ("engine/comment_reply.py", ("def enabled(", "def skip_reason(", "def clean_reply(",
                                             "def random_delay(", "def draft_reply(",
                                             "def process_video(", "NEED_SCOPE_MSG")),
                ("engine/audio_norm.py", ("def loudnorm_filter(", "def measure_loudness(",
                                          "def normalize_file(", "def mux_af(")),
                ("engine/topic_queue.py", ("def rotation(", "def structure_rule(",
                                           "def parse_topic_bank_md(", "def build_seed_queue(",
                                           "def parse_benchmark_md(", "def apply_scorecard_boost(",
                                           "def take_next(")),
                ("engine/quality_guard.py", ("def first15_report(")),
                ("engine/monetization.py", ("def ab_sets(", "def ensure_chapter_block(",
                                            "def auto_chapters(", "SHORTS_END_LINE")),
                ("engine/youtube_upload.py", ("def auto_playlist_video(", "def list_comments(",
                                              "def reply_comment(", "PLAYLIST_BY_FORMAT")),
                ("engine/curiosity.py", ("def paid_explain_plan(", "def paid_explain_budget(")),
                ("engine/formats.py", ("def channel_format(", "def lock_for_channel(",
                                       "def rpm_report(", "def rpm_rank(")),
        ):
            src = _read(modname)
            for w in words:
                self.assertTrue(w in src, "%s: %s" % (modname, w))


# ================================================================ ① 채널별 포맷 자동 고정
class ChannelFormatLockTest(unittest.TestCase):
    def test_channel_format_detection(self):
        self.assertEqual(fm.channel_format("algobomyeon", "알고보면 TV"), fm.CURIOSITY)
        self.assertEqual(fm.channel_format("", "알고보면 TV"), fm.CURIOSITY)
        self.assertEqual(fm.channel_format("", "", "@algobomyeon_tv"), fm.CURIOSITY)
        self.assertEqual(fm.channel_format("moneycheck", "머니체크 TV"), fm.MONEYCHECK)
        self.assertEqual(fm.channel_format("", "머니체크TV"), fm.MONEYCHECK)
        self.assertEqual(fm.channel_format("", "", "@moneycheck_tv"), fm.MONEYCHECK)
        self.assertEqual(fm.channel_format("ch9", "새 채널"), "")

    def test_detect_locks_channel_over_stray_preset(self):
        # 전역 storyPreset 이 무엇이든 채널 고정 포맷이 최우선
        self.assertEqual(fm.detect("health", "squat", "", "algobomyeon", "알고보면 TV", "아침 기립성 저혈압"),
                         fm.CURIOSITY)
        self.assertEqual(fm.detect("health", "curiosity", "", "moneycheck", "머니체크 TV",
                                   "국민연금 조기수령"), fm.MONEYCHECK)
        # 비-health 모드는 잠기지 않는다
        self.assertEqual(fm.detect("history", "curiosity", "", "algobomyeon", "알고보면 TV", "임꺽정"), "")

    def test_lock_preset(self):
        p, lk = fm.lock_preset({"id": "algobomyeon", "name": "알고보면 TV"}, "health", "squat")
        self.assertEqual(p, "curiosity")
        self.assertTrue(lk["locked"])
        p2, lk2 = fm.lock_preset({"id": "moneycheck", "name": "머니체크 TV"}, "health", "curiosity")
        self.assertEqual(p2, "squat")
        self.assertEqual(lk2["format"], "moneycheck")
        p3, lk3 = fm.lock_preset({"id": "ch9", "name": "새 채널"}, "health", "posture")
        self.assertEqual(p3, "posture")
        self.assertFalse(lk3["locked"])
        # history 모드는 잠금 없음
        p4, lk4 = fm.lock_preset({"id": "algobomyeon"}, "history", "issue")
        self.assertEqual((p4, lk4["locked"]), ("issue", False))

    def test_channel_profiles_have_locked_format(self):
        profs = ch_mod.normalize({})
        by = {p["id"]: p for p in profs}
        self.assertEqual(by["algobomyeon"]["defaultFormat"], "curiosity")
        self.assertEqual(by["algobomyeon"]["defaultPreset"], "curiosity")
        self.assertEqual(by["moneycheck"]["defaultFormat"], "moneycheck")
        self.assertEqual(by["moneycheck"]["defaultPreset"], "squat")
        # 저장값이 지워지거나 바뀌어도 다시 못 박는다
        profs2 = ch_mod.normalize({"channels": [
            {"id": "algobomyeon", "name": "알고보면 TV", "defaultPreset": "squat", "defaultFormat": ""},
            {"id": "moneycheck", "name": "머니체크 TV", "defaultPreset": "curiosity"}]})
        by2 = {p["id"]: p for p in profs2}
        self.assertEqual(by2["algobomyeon"]["defaultPreset"], "curiosity")
        self.assertEqual(by2["moneycheck"]["defaultPreset"], "squat")
        self.assertEqual(by2["moneycheck"]["defaultFormat"], "moneycheck")
        sm = ch_mod.summary({})
        self.assertTrue(all("defaultFormat" in c for c in sm["channels"]))
        self.assertEqual(ch_mod.format_of(by["moneycheck"]), "moneycheck")


# ================================================================ ② AI 자동 댓글 답글
class CommentReplyTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2357_cr_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_switch_and_max_per_run(self):
        self.assertTrue(cr.enabled({}))
        self.assertTrue(cr.enabled({"autoCommentReply": True}))
        self.assertFalse(cr.enabled({"autoCommentReply": False}))
        self.assertEqual(cr.max_per_run({}), cr.DEFAULT_MAX_PER_RUN)
        self.assertEqual(cr.max_per_run({"commentReplyMaxPerRun": 5}), 5)
        self.assertEqual(cr.max_per_run({"commentReplyMaxPerRun": 999}), 20)

    def test_spam_abuse_ad_are_skipped(self):
        for bad, why in (("카톡 주세요 부업 알바", "ad"), ("https://spam.example/x 보세요", "ad"),
                         ("02-1234-5678 로 전화", "ad"), ("병신같은 영상", "abuse"),
                         ("ㅅㅂ 뭐야", "abuse"), ("", "too-short")):
            self.assertEqual(cr.skip_reason(bad), why, bad)
            self.assertTrue(cr.is_spam_or_abuse(bad))
        self.assertEqual(cr.skip_reason("와 엘리베이터 원리가 이렇게 심오한 줄 몰랐어요"), "")
        self.assertEqual(cr.skip_reason("8가닥 중 1가닥이면 정말 안 떨어지는 건가요?"), "")

    def test_clean_reply_two_lines_and_limit(self):
        t = cr.clean_reply("AI: 답글: 고마워요!\n두 번째 줄입니다\n세 번째 줄은 버린다", max_chars=80)
        self.assertLessEqual(len(t.splitlines()), 2)
        self.assertNotIn("세 번째", t)
        self.assertNotIn("AI:", t)
        long = cr.clean_reply("가" * 200, max_chars=30)
        self.assertLessEqual(len(long), 31)
        self.assertTrue(long.endswith("…"))

    def test_draft_reply_generator_fallback_and_skip(self):
        d = cr.draft_reply("정말 안 떨어지는 건가요?", TITLE,
                           generator=lambda p: "네, 8가닥 중 한 가닥만 남아도 버팁니다!")
        self.assertTrue(d["ok"])
        self.assertEqual(d["source"], "gemini")
        self.assertIn("8가닥", d["text"])
        # 무료 Gemini 키가 없으면 0원 폴백
        d2 = cr.draft_reply("정말 안 떨어지는 건가요?", TITLE, settings={})
        self.assertTrue(d2["ok"])
        self.assertEqual(d2["source"], "fallback")
        self.assertTrue(d2["text"])
        # 악플·광고는 답글 자체를 만들지 않는다
        d3 = cr.draft_reply("카톡으로 문의하세요 http://x.kr", TITLE, settings={})
        self.assertTrue(d3["skipped"])
        self.assertEqual(d3["reason"], "ad")
        # 스위치 OFF
        d4 = cr.draft_reply("좋은 영상이네요", TITLE, settings={"autoCommentReply": False})
        self.assertTrue(d4["skipped"])

    def test_random_delay_bounds(self):
        class R(object):
            def __init__(self):
                self.n = 0

            def uniform(self, a, b):
                self.n += 1
                return (a + b) / 2.0
        r = R()
        v = cr.random_delay(rng=r)
        self.assertEqual(v, round((cr.DELAY_LO + cr.DELAY_HI) / 2.0, 1))
        self.assertEqual(r.n, 1)

    def test_process_video_replies_random_delay_and_remembers(self):
        state = os.path.join(self.td, "state.json")
        comments = [
            {"id": "c1", "text": "정말 떨어지지 않나요? 원리가 궁금해요"},
            {"id": "c2", "text": "카톡 주세요 부업 홍보 http://spam.kr"},
            {"id": "c3", "text": "잘 봤습니다 고맙습니다"},
            {"id": "c4", "text": "8가닥이라니 대단하네요"},
            {"id": "c5", "text": "또 봐야지"},
        ]
        replied, slept = [], []

        class Rng(object):
            def uniform(self, a, b):
                return 20.0

        def fetcher(vid):
            return comments

        def replier(vid, cid, text):
            replied.append((cid, text))
            return {"ok": True, "commentId": "r_" + cid}

        res = cr.process_video("vid123", title=TITLE, settings={"autoCommentReply": True,
                                                                 "commentReplyMaxPerRun": 2},
                               fetcher=fetcher, replier=replier,
                               generator=lambda p: "고마워요! 영상에서 자세히 다뤘답니다.",
                               rng=Rng(), sleep=slept.append, state_path_arg=state,
                               log=lambda *_: None)
        self.assertEqual(res["replied"], 2)            # 1회 최대 2개
        self.assertEqual([r[0] for r in replied], ["c1", "c3"])
        self.assertEqual(slept, [20.0, 20.0])          # 랜덤 지연 적용
        self.assertEqual(res["skippedComments"], 1)    # 광고 1건 스킵
        self.assertTrue(any(r[1].startswith("고마워요") for r in replied))
        # 같은 댓글에 다시 답하지 않는다 (상태 기억)
        replied[:] = []
        res2 = cr.process_video("vid123", title=TITLE, settings={"autoCommentReply": True,
                                                                  "commentReplyMaxPerRun": 5},
                                fetcher=fetcher, replier=replier,
                                generator=lambda p: "또 답장", rng=Rng(),
                                sleep=slept.append, state_path_arg=state, log=lambda *_: None)
        self.assertEqual([r[0] for r in replied], ["c4", "c5"])
        self.assertEqual(res2["replied"], 2)

    def test_process_video_safely_skips_without_comment_scope(self):
        old = yt.can_comment
        yt.can_comment = lambda *a, **k: False
        try:
            logs = []
            res = cr.process_video("vidx", title="t", settings={"autoCommentReply": True},
                                   state_path_arg=os.path.join(self.td, "s2.json"),
                                   log=logs.append)
        finally:
            yt.can_comment = old
        self.assertTrue(res["skipped"])
        self.assertIn("force-ssl", res["reason"])
        self.assertTrue(any("force-ssl" in m for m in logs))
        self.assertEqual(res["fetched"], 0)

    def test_process_video_switch_off(self):
        res = cr.process_video("vid1", settings={"autoCommentReply": False},
                               state_path_arg=os.path.join(self.td, "s3.json"))
        self.assertTrue(res["skipped"])
        self.assertIn("OFF", res["reason"])

    def test_youtube_upload_comment_helpers_wired(self):
        src = _read("engine/youtube_upload.py")
        self.assertIn("commentThreads?part=snippet&videoId=", src)
        self.assertIn("comments?part=snippet", src)
        self.assertIn("parentId", src)


# ================================================================ ③ 쇼츠 → 본편 유입 고정 멘트
class ShortsFunnelTest(unittest.TestCase):
    def test_funnel_has_fixed_end_line_and_checklist(self):
        f = mon.shorts_funnel("", "연금 조기수령 실수 5가지")
        self.assertEqual(f["endLine"], "뒷원리는 아래 관련 동영상")
        self.assertIn("뒷원리는 아래 관련 동영상", f["description"])
        self.assertIn("뒷원리는 아래 관련 동영상", f["comment"])
        self.assertIn("본편 전체 보기", f["description"])
        self.assertIn("{MAIN_VIDEO_URL}", f["description"])
        self.assertIn("{MAIN_VIDEO_URL}", f["comment"])
        chk = " ".join(f["checklist"])
        self.assertIn("관련 동영상", chk)
        self.assertIn("업로드 직후", chk)
        c = mon.shorts_pinned_comment("https://youtu.be/abc", "제목")
        self.assertIn("https://youtu.be/abc", c)
        self.assertIn("뒷원리는 아래 관련 동영상", c)

    def test_shorts_module_end_line_and_auto_description(self):
        self.assertEqual(shorts_mod.END_LINE_FIXED, "뒷원리는 아래 관련 동영상")
        self.assertEqual(shorts_mod.end_card_lines("제목")[0], "뒷원리는 아래 관련 동영상")
        d = auto_mod.shorts_description({"hashtags": ["#일상원리"]}, "https://youtu.be/M1", "제목")
        self.assertTrue(d.startswith("본편에서 이어집니다"))
        self.assertIn("뒷원리는 아래 관련 동영상", d)
        self.assertIn("https://youtu.be/M1", d)
        self.assertIn("#Shorts", d)

    def test_upload_episode_health_shorts_comment_uses_fixed_line(self):
        tmp = tempfile.mkdtemp(prefix="hm2357_sh_")
        self.addCleanup(shutil.rmtree, tmp, True)
        for n in ("본편.mp4", "쇼츠_예고편.mp4"):
            with open(os.path.join(tmp, n), "wb") as f:
                f.write(b"x")
        comments = []

        def uploader(path, title, desc, **kw):
            return {"videoId": "V1" if "본편" in path else "S1", "url": "https://youtu.be/V1",
                    "privacy": kw.get("privacy")}

        def commenter(vid, text, **kw):
            comments.append((vid, text))
            return {"posted": True}

        res = {"title": TITLE, "titles": [TITLE], "description": "설명", "video": "본편.mp4",
               "shorts": "쇼츠_예고편.mp4", "folder": tmp, "mode": "health", "preset": "curiosity"}
        out = auto_mod.upload_episode(res, "unlisted", log=lambda *_: None,
                                      uploader=uploader, commenter=commenter)
        self.assertEqual(out["status"], "done")
        sh = [c for c in comments if c[0] == "S1"]
        self.assertEqual(len(sh), 1)
        self.assertIn("뒷원리는 아래 관련 동영상", sh[0][1])
        self.assertIn("https://youtu.be/V1", sh[0][1])


# ================================================================ ④ 첫 15초 이탈 방지 게이트
class First15GateTest(unittest.TestCase):
    def _plan(self, durs):
        return [{"duration": d} for d in durs]

    def test_pass_with_question_twist_and_ai_cut(self):
        scenes = [{"text": "15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까요? 다들 그대로 떨어진다고 하지만 실제로는 달라요."}]
        recs = [{"scene": 0, "cut_no": 1, "ai_explain": True, "path": "a.jpg"},
                {"scene": 1, "cut_no": 2, "kind": "photo"}]
        rep = qg.first15_report(self._plan([8, 8, 8]), scenes, recs)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["question"])
        self.assertTrue(rep["twist"])
        self.assertTrue(rep["keyCut"])
        self.assertIn("첫 15초 게이트 ✓", rep["line"])

    def test_missing_question_is_flagged(self):
        scenes = [{"text": "엘리베이터는 8가닥 와이어로 지탱합니다. 실제로는 안전합니다."}]
        recs = [{"scene": 0, "cut_no": 1, "ai_explain": True}]
        rep = qg.first15_report(self._plan([10, 10]), scenes, recs)
        self.assertFalse(rep["ok"])
        self.assertFalse(rep["question"])
        self.assertTrue(any("질문" in x for x in rep["issues"]))

    def test_missing_twist_and_key_cut_are_flagged(self):
        scenes = [{"text": "이 영상은 엘리베이터 구조를 살펴봅니다."}]
        recs = [{"scene": 3, "cut_no": 9, "kind": "photo", "path": "late.jpg"}]
        rep = qg.first15_report(self._plan([10, 10]), scenes, recs)
        self.assertFalse(rep["ok"])
        self.assertFalse(rep["twist"])
        self.assertFalse(rep["keyCut"])
        self.assertTrue(any("반전 훅" in x for x in rep["issues"]))
        self.assertTrue(any("대표 단면" in x for x in rep["issues"]))
        self.assertEqual(rep["cuts"], 0)

    def test_window_stops_at_15_seconds(self):
        scenes = [{"text": "첫 장면"}, {"text": "둘째 장면 정말 왜?"}, {"text": "셋째 장면 반전 실제로는"}]
        rep = qg.first15_report(self._plan([7, 7, 7]), scenes, [])
        self.assertEqual(rep["scenes"], 3)   # 7+6.2+6.2=19.4 ≥ 15 → 3장면까지
        self.assertEqual(rep["seconds"], 19.4)


# ================================================================ ⑤ 제목·썸네일 A/B 3세트
class ABSetsTest(unittest.TestCase):
    def test_ab_sets_three_distinct_sets(self):
        meta = {"titles": [TITLE, "15층 엘리베이터 케이블 8가닥의 비밀",
                           "엘리베이터가 떨어지지 않는 이유는?"],
                "thumbnail_lines": ["15층 엘리베이터", "정말 떨어질까?"],
                "thumbnail_alt_lines": ["8가닥 와이어", "한 가닥이면 버틴다"]}
        sets = mon.ab_sets(meta, axis="home", channel="알고보면 TV")
        self.assertEqual(len(sets), 3)
        self.assertEqual([s["id"] for s in sets], ["A", "B", "C"])
        self.assertEqual(len({s["title"] for s in sets}), 3)
        for s in sets:
            self.assertTrue(s["title"])
            self.assertGreaterEqual(len(s["thumbnailLines"]), 1)
            self.assertLessEqual(len(s["thumbnailLines"]), 2)
            self.assertTrue(s["label"])
        self.assertEqual(sets[0]["title"], TITLE)
        self.assertEqual(sets[0]["thumbnailLines"][0], "15층 엘리베이터")

    def test_ab_sets_fills_missing_from_title(self):
        sets = mon.ab_sets({"titles": [TITLE]}, plan={"title": TITLE, "scenes": [{"heading": "a"}]},
                           axis="money", channel="머니체크 TV")
        self.assertEqual(len(sets), 3)
        for s in sets:
            self.assertTrue(s["title"].strip())
            self.assertTrue(s["thumbnailLines"])

    def test_meta_files_write_ab_sets(self):
        srv = _load_server()
        td = tempfile.mkdtemp(prefix="hm2357_meta_")
        self.addCleanup(shutil.rmtree, td, True)
        meta = {"titles": [TITLE, "B제목", "C제목"], "thumbnail_lines": ["15층", "떨어질까?"],
                "thumbnail_alt_lines": ["8가닥", "버틴다"], "description": "설명", "hashtags": ["#a"],
                "tags": ["tag"], "pinned_comment": "댓글",
                "abSets": mon.ab_sets({"titles": [TITLE, "B제목", "C제목"],
                                       "thumbnail_lines": ["15층", "떨어질까?"],
                                       "thumbnail_alt_lines": ["8가닥", "버틴다"]}),
                "structure": "A→B→C 원리",
                "shortsFunnel": mon.shorts_funnel("", TITLE)}
        srv._write_meta_files(td, meta, [{"t": 0, "label": "오프닝"}],
                              {"title": TITLE, "scenes": [{"text": GOOD_TEXT}]},
                              {"pages": []}, 500, [{"text": GOOD_TEXT}], mode="health",
                              preset="curiosity")
        txt = open(os.path.join(td, "유튜브_제목설명.txt"), encoding="utf-8").read()
        self.assertIn("A/B 후보 3세트", txt)
        self.assertIn("A · 제목", txt)
        self.assertIn("B · 제목", txt)
        m = json.load(open(os.path.join(td, "메타.json"), encoding="utf-8"))
        self.assertEqual(len(m.get("abSets") or []), 3)
        self.assertEqual(m.get("structure"), "A→B→C 원리")


# ================================================================ ⑥ 유료 그림 편당 예산 상한 가드
class PaidBudgetTest(unittest.TestCase):
    def test_budget_default_and_plan(self):
        self.assertEqual(cu.paid_explain_budget({}), 2000)
        self.assertEqual(cu.paid_explain_budget({"paidExplainBudgetWon": 500}), 500)
        self.assertEqual(cu.paid_explain_budget({"paidExplainBudgetWon": ""}), 2000)
        self.assertEqual(cu.paid_explain_budget({"paidExplainBudgetWon": "abc"}), 2000)
        s = {"explainImageEngine": "nano3", "paidExplainCount": 28}
        p = cu.paid_explain_plan(s)
        self.assertEqual(p["requested"], 28)
        self.assertEqual(p["allowed"], 28)           # 28 × 70.56 = 1,976원 ≤ 2,000원
        self.assertFalse(p["capped"])
        self.assertFalse(p["blocked"])
        self.assertEqual(p["budgetWon"], 2000)
        self.assertEqual(p["perWon"], 71)
        self.assertLessEqual(p["estimatedWon"], 2000)

    def test_budget_caps_and_hard_blocks(self):
        p30 = cu.paid_explain_plan({"explainImageEngine": "nano3", "paidExplainCount": 30})
        self.assertEqual(p30["allowed"], 28)          # 2,000원 예산 → 28장까지만
        self.assertTrue(p30["capped"])
        p500 = cu.paid_explain_plan({"explainImageEngine": "nano3", "paidExplainCount": 28,
                                     "paidExplainBudgetWon": 500})
        self.assertEqual(p500["allowed"], 7)          # 500 ÷ 70.56 = 7.08 → 7장
        self.assertTrue(p500["capped"])
        p0 = cu.paid_explain_plan({"explainImageEngine": "nano3", "paidExplainCount": 28,
                                   "paidExplainBudgetWon": 0})
        self.assertEqual(p0["allowed"], 0)
        self.assertTrue(p0["blocked"])
        self.assertIn("차단", p0["line"])
        # 유료 엔진이 아니면 0장
        pn = cu.paid_explain_plan({"explainImageEngine": "free", "paidExplainCount": 28})
        self.assertEqual(pn["allowed"], 0)
        self.assertFalse(pn["blocked"])

    def test_hard_block_in_expand_cuts_loop(self):
        td = tempfile.mkdtemp(prefix="hm2357_budget_")
        self.addCleanup(shutil.rmtree, td, True)
        tp = cu.templates(TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(4):
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": GOOD_TEXT})
            sents, k = [], 0
            for p in re.split(r"(?<=[.?!])\s+", GOOD_TEXT):
                p = p.strip()
                if not p:
                    continue
                if not p.endswith((".", "?", "!")):
                    p += "."
                sents.append({"text": p, "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
                k += 1
            narr.append({"text": GOOD_TEXT, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 3.1 + 0.6, 2), "cues": []})
        board = {"preset": "curiosity", "title": TITLE, "slides": slides}
        old_dl = hm.download_photo
        hm.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            stills = hm.build_stills(board, 4, td, log=lambda *_: None, photos=False)
        finally:
            hm.download_photo = old_dl
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]

        def fake_search(q, s, limit=12, page=1):
            toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
            out = []
            for k in range(max(12, int(limit or 12))):
                h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
                tags = " ".join(toks + ["elevator", "cable", "steel"])
                out.append({"id": "cid_" + h, "url": "https://pix.test/c_%s.jpg" % h,
                            "title": tags, "tags": tags, "creator": "Pixer",
                            "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pix.test/" + h, "width": 1600, "height": 900})
            return out

        class FakePaid(object):
            def __init__(self):
                self.calls = 0

            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                self.calls += 1
                _solid(path, 1280, 720, 205)
                # 장당 원가가 예상(71원)보다 비싼 경우도 예산 상한이 하드 차단한다
                return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                        "engineKey": "nano3", "seconds": 0.2, "cost": 130, "usd": 0.0504}

        fake = FakePaid()
        old_dl = hm.download_photo
        hm.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            cuts, plan, info = hm.expand_cuts(
                board, scenes, narr, sp, stills, td, log=lambda *_: None,
                searcher=fake_search, videos=False, max_seg=5.3, min_seg=3.0, xfade=0.0,
                settings={"explainImageEngine": "nano3", "paidExplainCount": 8,
                          "paidGeminiKey": "PAIDKEY123456", "paidExplainBudgetWon": 200},
                should_stop=lambda: False, paid_ai_generator=fake)
        finally:
            hm.download_photo = old_dl
        ai = info.get("aiExplain") or {}
        self.assertEqual(ai.get("budgetWon"), 200)
        self.assertTrue(ai.get("budgetCapped"))
        self.assertEqual(int(ai.get("paidGenerated") or 0), 1)   # 130원 1장 뒤 130+71>200 → 하드 차단
        self.assertGreaterEqual(int(ai.get("budgetBlocked") or 0), 1)
        self.assertEqual(int(ai.get("paidWon") or 0), 130 * int(ai.get("paidGenerated") or 0))
        self.assertLessEqual(int(ai.get("paidWon") or 0), 200)
        self.assertEqual(int(info.get("paidAiCount") or 0), int(ai.get("paidGenerated") or 0))
        self.assertEqual(int(fake.calls), 1)

    def test_apply_paid_explain_accepts_budget_setting(self):
        srv = _load_server()
        s = {}
        srv._apply_paid_explain(s, {"explainImageEngine": "nano3", "paidExplainCount": 28,
                                    "paidExplainBudgetWon": 1500}, "health", "curiosity")
        self.assertEqual(s.get("paidExplainBudgetWon"), 1500)
        self.assertEqual(s.get("paidExplainCount"), 28)


# ================================================================ ⑦ · ⑩ 주제 큐 · 성적표 · 벤치마킹
class TopicQueueTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2357_tq_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_structure_rotation_cycles_four(self):
        labels = [s["label"] for s in tq.rotation(6)]
        self.assertEqual(labels[:4], ["A→B→C 원리", "오해→반전", "A vs B 비교", "극단 가정"])
        self.assertEqual(labels[4], "A→B→C 원리")
        self.assertEqual(tq.next_structure(2)["label"], "A vs B 비교")
        for lab in tq.STRUCTURE_LABELS:
            self.assertTrue(tq.structure_rule(lab))
        self.assertTrue(tq.structure_rule("A→B→C 원리"))
        self.assertEqual(tq.structure_rule("없는 구조"), "")

    def test_parse_topic_bank_md_and_seed_queue(self):
        md = "\n".join([
            "| # | 메인 제목 | 소재 | 핵심 숫자 | 대표 컷 |",
            "|---|---|---|---|---|",
            "| 1 | 비행기 화장실 변기, 10km 상공에서 물 없이 어떻게 오물을 빨아들일까? | 비행기 화장실 | 10km | 단면 |",
            "| 2 | 지하철 터널 1km, 폭우가 쏟아지면 물은 어디로 갈까? | 터널 배수 | 100mm | 집수정 |",
            "| 3 | 아파트 40층 수돗물, 1층과 똑같은 세기로 나오는 걸까? | 급수 조닝 | 40층 | 급수관 |",
        ])
        rows = tq.parse_topic_bank_md(md)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["rank"], 1)
        self.assertIn("비행기", rows[0]["title"])
        bank = os.path.join(self.td, "bank.md")
        with open(bank, "w", encoding="utf-8") as f:
            f.write(md)
        qpath = os.path.join(self.td, "q.json")
        q = tq.build_seed_queue(channel="algobomyeon", bank_path=bank, path=qpath)
        self.assertEqual(len(q["items"]), 3)
        self.assertEqual([it["structure"] for it in q["items"]][:4],
                         ["A→B→C 원리", "오해→반전", "A vs B 비교"])
        self.assertTrue(os.path.isfile(qpath))
        got = tq.take_next("algobomyeon", 2, path=qpath)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["title"], rows[0]["title"])
        self.assertEqual(got[1]["structure"], "오해→반전")
        q2 = tq.load_queue("algobomyeon", path=qpath)
        self.assertEqual(sum(1 for it in q2["items"] if it.get("used")), 2)
        self.assertEqual(q2["rotationIndex"], 2)
        got2 = tq.take_next("algobomyeon", 5, path=qpath, exclude=[rows[2]["title"]])
        self.assertEqual(got2, [])
        sm = tq.queue_summary(q2)
        self.assertEqual(sm["remaining"], 1)

    def test_parse_benchmark_md_and_add(self):
        md = "\n".join([
            "## 주간 1~10등",
            "| 순위 | 원본 제목 | 조회수 |",
            "|---|---|---|",
            "| 1 | 비행기 변기는 10km 상공에서 어떻게 오물을 빨아들일까? | 120만 |",
            "| 2 | 지하철 터널 1km 폭우가 쏟아지면 물은 어디로 갈까? | 80만 |",
            "- 고속도로 하이패스, 80km/h로 지나가도 요금은 어떻게 빠질까? — 50만",
        ])
        rows = tq.parse_benchmark_md(md)
        titles = " ".join(r["title"] for r in rows)
        self.assertIn("비행기", titles)
        self.assertIn("하이패스", titles)
        q = tq.load_queue("algobomyeon", path=os.path.join(self.td, "q2.json"))
        n = tq._merge_items(q, rows, source="benchmark")
        self.assertEqual(n, len(rows))
        q["items"] = q["items"][:n]
        tq.save_queue(q, path=os.path.join(self.td, "q2.json"))
        # 중복은 다시 들어가지 않는다
        self.assertEqual(tq._merge_items(q, rows, source="benchmark"), 0)

    def test_scorecard_top_and_boost(self):
        rows = [
            {"title": "아파트 엘리베이터 케이블 안전 구조", "views": 12000, "watchMinutes": 4000},
            {"title": "스쿼트 자세 교정", "views": 30000, "watchMinutes": 200},
            {"title": "지하철 터널 배수 펌프", "views": 8000, "watchMinutes": 1200},
        ]
        top = tq.normalize_scorecard(rows, limit=2)
        self.assertEqual(top[0]["rank"], 1)
        self.assertIn("스쿼트", top[0]["title"])           # 30,000 + 300 = 30,300
        self.assertIn("엘리베이터", top[1]["title"])       # 12,000 + 6,000 = 18,000
        q = {"channel": "algobomyeon", "rotationIndex": 0, "notes": [], "items": [
            {"title": "엘리베이터 도르래와 와이어 로프", "used": False, "bonus": 0},
            {"title": "자전거 체인 원리", "used": False, "bonus": 0},
            {"title": "스쿼트 무릎 자세 교정", "used": False, "bonus": 0},
        ]}
        notes = tq.apply_scorecard_boost(q, rows, limit=2, path=os.path.join(self.td, "q_boost.json"))
        by = {it["title"]: it for it in q["items"]}
        self.assertGreater(by["엘리베이터 도르래와 와이어 로프"]["bonus"], 0)
        self.assertEqual(by["엘리베이터 도르래와 와이어 로프"]["basedOn"], top[1]["title"])
        self.assertGreater(by["스쿼트 무릎 자세 교정"]["bonus"], 0)
        self.assertEqual(by["스쿼트 무릎 자세 교정"]["basedOn"], top[0]["title"])
        self.assertEqual(by["자전거 체인 원리"]["bonus"], 0)
        self.assertTrue(notes["boosted"])
        self.assertIn("가산점", notes["line"])
        self.assertTrue(q["notes"])
        # 배치 직전 주제 목록 재정렬 (가산점 높은 주제가 앞으로)
        topics = [{"title": "자전거 체인 원리"}, {"title": "엘리베이터 도르래와 와이어 로프"}]
        ordered, note = tq.boost_topics(topics, rows, limit=2)
        self.assertIn("엘리베이터", ordered[0]["title"])
        self.assertEqual(len(note["boosted"]), 1)
        # 성적표 파일 저장/불러오기
        sp = os.path.join(self.td, "sc.json")
        tq.save_scorecard(rows, channel="algobomyeon", path=sp)
        self.assertEqual(len(tq.load_scorecard("algobomyeon", path=sp)), 3)

    def test_take_next_prefers_bonus(self):
        qpath = os.path.join(self.td, "q3.json")
        tq.save_queue({"channel": "algobomyeon", "rotationIndex": 0, "notes": [], "items": [
            {"title": "주제 가", "used": False, "bonus": 0, "structure": ""},
            {"title": "주제 나", "used": False, "bonus": 5, "structure": "오해→반전"},
        ]}, path=qpath)
        got = tq.take_next("algobomyeon", 1, path=qpath)
        self.assertEqual(got[0]["title"], "주제 나")
        self.assertEqual(got[0]["structure"], "오해→반전")


# ================================================================ ⑧ 황금 시간대 자동 예약 공개
class GoldenPublishTest(unittest.TestCase):
    def test_golden_publish_slot_calculation(self):
        tz = auto_mod.KST
        # 새벽 3시 완성 → 오늘 18:30
        a = auto_mod.golden_publish_slot(now=datetime(2026, 12, 27, 3, 0, tzinfo=tz))
        self.assertIn("2026-12-27T18:30:00", a)
        # 18:20 완성 → 18:30 은 15분 뒤 예약 최소(30분)에 못 미쳐 18:50
        b = auto_mod.golden_publish_slot(now=datetime(2026, 12, 27, 18, 20, tzinfo=tz))
        self.assertIn("2026-12-27T18:50:00", b)
        # 19:05 → 이미 시간대 안 → 다음 10분 단위(19:40 ≥ 19:35)
        c = auto_mod.golden_publish_slot(now=datetime(2026, 12, 27, 19, 5, tzinfo=tz))
        self.assertIn("2026-12-27T19:40:00", c)
        # 21:00 → 내일 18:30
        d = auto_mod.golden_publish_slot(now=datetime(2026, 12, 27, 21, 0, tzinfo=tz))
        self.assertIn("2026-12-28T18:30:00", d)
        for s in (a, b, c, d):
            dt = datetime.fromisoformat(s)
            self.assertGreaterEqual((dt.hour, dt.minute), (18, 30))
            self.assertLessEqual((dt.hour, dt.minute), (20, 0))

    def test_golden_publish_enabled_default(self):
        self.assertTrue(auto_mod.golden_publish_enabled({"goldenPublishAuto": True}))
        self.assertFalse(auto_mod.golden_publish_enabled({"goldenPublishAuto": False}))
        self.assertTrue(auto_mod.golden_publish_enabled({}))
        self.assertTrue(util_mod.DEFAULT_SETTINGS.get("goldenPublishAuto"))

    def test_upload_episode_golden_uses_evening_slot(self):
        tmp = tempfile.mkdtemp(prefix="hm2357_g_")
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, "본편.mp4"), "wb") as f:
            f.write(b"x")
        seen = {}

        def uploader(path, title, desc, **kw):
            seen["publish_at"] = kw.get("publish_at")
            return {"videoId": "v1", "url": "https://youtu.be/v1", "privacy": kw.get("privacy"),
                    "publishAt": kw.get("publish_at") or ""}

        res = {"title": "제목", "titles": ["제목"], "description": "설명", "video": "본편.mp4",
               "folder": tmp, "mode": "health"}
        out = auto_mod.upload_episode(res, "golden", log=lambda *_: None, uploader=uploader,
                                      comment=False, settings={"goldenPublishAuto": True})
        self.assertEqual(out["status"], "done")
        pa = seen["publish_at"]
        self.assertTrue(pa)
        dt = datetime.fromisoformat(pa)
        self.assertTrue((dt.hour, dt.minute) >= (18, 30), pa)
        self.assertTrue((dt.hour, dt.minute) <= (20, 0), pa)
        # 옵션 OFF 면 기존 golden_slots (아침 포함) 그대로
        seen.clear()
        auto_mod.upload_episode(res, "golden", log=lambda *_: None, uploader=uploader,
                                comment=False, settings={"goldenPublishAuto": False})
        self.assertEqual(seen["publish_at"], auto_mod.golden_slots(1)[0])

    def test_server_state_reports_golden_option(self):
        srv = _load_server()
        src = _read("서버.py")
        self.assertIn("goldenPublishAuto", src)
        self.assertIn("goldenPublishEvening", src)
        self.assertEqual(auto_mod.GOLDEN_EVENING, ((18, 30), (20, 0)))


# ================================================================ ⑨ -14 LUFS 자동 맞춤
class AudioNormTest(unittest.TestCase):
    def test_loudnorm_filter_and_measured(self):
        f = an.loudnorm_filter()
        self.assertEqual(f, "loudnorm=I=-14.0:LRA=11.0:TP=-1.0")
        f2 = an.loudnorm_filter(measured={"input_i": "-20.5", "input_tp": "-2.0",
                                          "input_lra": "7.0", "input_thresh": "-30.5",
                                          "target_offset": "0.2"})
        self.assertIn("measured_I=-20.5", f2)
        self.assertIn("linear=true", f2)
        self.assertIn("I=-14.0", f2)
        # 측정값이 inf 면 1패스로 안전하게
        f3 = an.loudnorm_filter(measured={"input_i": "-inf", "input_tp": "-inf",
                                          "input_lra": "0", "input_thresh": "-inf"})
        self.assertEqual(f3, f)

    def test_parse_and_measure_loudness(self):
        sample = ('[Parsed_loudnorm_0 @ 0x1] \n{\n "input_i" : "-19.42",\n "input_tp" : "-1.50",\n'
                  ' "input_lra" : "6.30",\n "input_thresh" : "-29.70",\n "target_offset" : "1.30"\n}')
        d = an.parse_loudnorm_json(sample)
        self.assertEqual(d["input_i"], "-19.42")
        self.assertEqual(d["target_offset"], "1.30")
        self.assertIsNone(an.parse_loudnorm_json("no json here"))
        td = tempfile.mkdtemp(prefix="hm2357_an_")
        self.addCleanup(shutil.rmtree, td, True)
        wav = os.path.join(td, "a.wav")
        with open(wav, "wb") as f:
            f.write(b"x")
        cmds = []

        def runner(cmd):
            cmds.append(cmd)
            return {"returncode": 0, "stdout": "", "stderr": sample}
        res = an.measure_loudness("ffmpeg", wav, runner=runner)
        self.assertTrue(res["ok"])
        self.assertEqual(res["input_i"], "-19.42")
        self.assertIn("loudnorm=", " ".join(cmds[0]))
        self.assertIn("print_format=json", " ".join(cmds[0]))

    def test_normalize_file_two_pass_and_single_pass_fallback(self):
        td = tempfile.mkdtemp(prefix="hm2357_an2_")
        self.addCleanup(shutil.rmtree, td, True)
        src = os.path.join(td, "in.wav")
        dst = os.path.join(td, "out.aac")
        with open(src, "wb") as f:
            f.write(b"x")
        sample = '{"input_i":"-19.0","input_tp":"-1.0","input_lra":"5.0","input_thresh":"-29.0","target_offset":"0.0"}'

        def runner(cmd):
            if "-f" in cmd and "null" in cmd:
                return {"returncode": 0, "stdout": "", "stderr": sample}
            with open(dst, "wb") as f:
                f.write(b"ok")
            return {"returncode": 0, "stdout": "", "stderr": ""}
        r = an.normalize_file("ffmpeg", src, dst, runner=runner)
        self.assertTrue(r["ok"])
        self.assertEqual(r["mode"], "two-pass")
        self.assertIn("measured_I=-19.0", r["filter"])
        self.assertEqual(r["measured"]["input_i"], "-19.0")
        # 측정 실패 → 1패스 loudnorm 으로 계속
        os.remove(dst)

        def runner2(cmd):
            if "-f" in cmd and "null" in cmd:
                return {"returncode": 0, "stdout": "", "stderr": "no json"}
            with open(dst, "wb") as f:
                f.write(b"ok")
            return {"returncode": 0, "stdout": "", "stderr": ""}
        r2 = an.normalize_file("ffmpeg", src, dst, runner=runner2)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["mode"], "single-pass")

    def test_mux_af_and_video_mux_audio_integration(self):
        self.assertEqual(an.mux_af(""), "loudnorm=I=-14.0:LRA=11.0:TP=-1.0")
        self.assertEqual(an.mux_af("anull"), "loudnorm=I=-14.0:LRA=11.0:TP=-1.0")
        chain = an.mux_af("afade=t=out:st=10.00:d=2")
        self.assertTrue(chain.startswith("afade=t=out:st=10.00:d=2,loudnorm="))
        self.assertTrue(an.is_loudnorm_chain(chain))
        td = tempfile.mkdtemp(prefix="hm2357_an3_")
        self.addCleanup(shutil.rmtree, td, True)
        calls = []
        old_run, old_dur = video_mod.run, video_mod._dur
        video_mod._dur = lambda *a, **k: 60.0
        video_mod.run = lambda cmd, **kw: calls.append(list(cmd))
        try:
            video_mod._mux_audio("ffmpeg", td, os.path.join(td, "m.mp4"),
                                 os.path.join(td, "a.wav"), os.path.join(td, "out.mp4"))
        finally:
            video_mod.run, video_mod._dur = old_run, old_dur
        self.assertEqual(len(calls), 1)
        af = calls[0][calls[0].index("-af") + 1]
        self.assertIn("loudnorm=I=-14.0", af)
        self.assertIn("afade=t=out", af)
        self.assertTrue(an.LAST.get("applied"))
        # loudnorm 이 실패하면 기존 체인으로 한 번 더 (안전 래퍼)
        calls[:] = []
        n = {"i": 0}

        def flaky(cmd, **kw):
            calls.append(list(cmd))
            n["i"] += 1
            if n["i"] == 1:
                raise RuntimeError("loudnorm unsupported")

        video_mod._dur = lambda *a, **k: 60.0
        video_mod.run = flaky
        try:
            video_mod._mux_audio("ffmpeg", td, os.path.join(td, "m.mp4"),
                                 os.path.join(td, "a.wav"), os.path.join(td, "out.mp4"))
        finally:
            video_mod.run, video_mod._dur = old_run, old_dur
        self.assertEqual(len(calls), 2)
        af2 = calls[1][calls[1].index("-af") + 1]
        self.assertNotIn("loudnorm", af2)
        self.assertTrue(an.LAST.get("fallback"))


# ================================================================ ⑪ 채널별 재생목록 자동 분류
class PlaylistTest(unittest.TestCase):
    def test_playlist_title_by_format(self):
        self.assertEqual(yt.playlist_title_for("curiosity"), "일상·도시 원리")
        self.assertEqual(yt.playlist_title_for("moneycheck"), "생활 금융")
        self.assertEqual(yt.playlist_title_for("health"), "")
        self.assertEqual(yt.PLAYLIST_BY_FORMAT["curiosity"], "일상·도시 원리")
        self.assertEqual(yt.PLAYLIST_BY_FORMAT["moneycheck"], "생활 금융")

    def test_auto_playlist_creates_and_adds(self):
        class Api(object):
            def __init__(self, have=""):
                self.have = have
                self.created, self.added = [], []

            def find(self, title):
                return self.have

            def create(self, title):
                self.created.append(title)
                return "PL_NEW"

            def add(self, vid, pid):
                self.added.append((vid, pid))
                return "PI1"
        api = Api(have="")
        logs = []
        r = yt.auto_playlist_video("VID1", fmt="curiosity", api=api, log=logs.append)
        self.assertTrue(r["added"])
        self.assertEqual(r["playlist"], "일상·도시 원리")
        self.assertEqual(api.created, ["일상·도시 원리"])
        self.assertEqual(api.added, [("VID1", "PL_NEW")])
        self.assertTrue(any("재생목록" in m for m in logs))
        # 이미 있으면 만들지 않고 추가만
        api2 = Api(have="PL_EXIST")
        r2 = yt.auto_playlist_video("VID2", fmt="moneycheck", api=api2)
        self.assertEqual(api2.created, [])
        self.assertEqual(api2.added, [("VID2", "PL_EXIST")])
        self.assertEqual(r2["playlist"], "생활 금융")

    def test_auto_playlist_safely_skips_without_scope(self):
        logs = []
        r = yt.auto_playlist_video("VID3", fmt="curiosity", scopes=[], log=logs.append)
        self.assertTrue(r["skipped"])
        self.assertFalse(r["added"])
        self.assertIn("권한", r["reason"])
        self.assertTrue(any("안전" in m for m in logs))
        # 대상 포맷이 아니면 skip
        r2 = yt.auto_playlist_video("VID4", fmt="health", api=object())
        self.assertTrue(r2["skipped"])
        self.assertIn("대상이 아닙니다", r2["reason"])
        # 권한 판정 함수
        self.assertFalse(yt.can_playlist(tok={"scope": "https://www.googleapis.com/auth/youtube.upload"}))
        self.assertTrue(yt.can_playlist(tok={"scope": "https://www.googleapis.com/auth/youtube.force-ssl"}))


# ================================================================ ⑫ 챕터 타임스탬프 자동 삽입
class ChapterStampTest(unittest.TestCase):
    def test_chapter_lines_start_at_zero(self):
        chs = [{"t": 125, "label": "원리"}, {"t": "03:10", "label": "반전"}]
        lines = mon.chapter_lines(chs)
        self.assertEqual(lines[0], "00:00 시작")
        self.assertEqual(lines[1], "02:05 원리")
        self.assertEqual(lines[2], "03:10 반전")

    def test_ensure_chapter_block_inserts_once(self):
        desc = "첫 문단 설명입니다.\n\n두 번째 문단입니다.\n\n#태그"
        chs = [{"t": 0, "label": "오프닝"}, {"t": 95, "label": "구조"}]
        out = mon.ensure_chapter_block(desc, chs)
        self.assertIn("⏱ 타임스탬프", out)
        self.assertIn("00:00 오프닝", out)
        self.assertIn("01:35 구조", out)
        # 멱등 — 이미 있으면 그대로
        self.assertEqual(mon.ensure_chapter_block(out, chs), out)
        self.assertEqual(mon.ensure_chapter_block(desc, []), desc)

    def test_auto_chapters_from_scene_plan(self):
        sp = [{"duration": 60} for _ in range(6)]
        plan = {"scenes": [{"heading": "장면 %d 보충" % (i + 1)} for i in range(6)]}
        chs = mon.auto_chapters(sp, plan=plan, target=3, min_gap=30.0, xfade=0.8)
        self.assertEqual(chs[0]["t"], 0)
        self.assertGreaterEqual(len(chs), 2)
        self.assertTrue(all(chs[i]["t"] < chs[i + 1]["t"] for i in range(len(chs) - 1)))

    def test_description_text_auto_inserts_chapters(self):
        srv = _load_server()
        meta = {"description": "요약 문단입니다.", "hashtags": ["#일상원리"], "title": "t"}
        data = {"pages": []}
        d = srv._description_text(meta, [{"t": 0, "label": "오프닝"}, {"t": 130, "label": "원리"}],
                                  data, mode="health")
        self.assertIn("00:00 오프닝", d)
        self.assertIn("02:10 원리", d)


# ================================================================ ⑬ 고단가 RPM 키워드 우선 점수제
class RpmScoreTest(unittest.TestCase):
    def test_rpm_report_scores_high_value_keywords(self):
        hi = fm.rpm_report("국민연금 조기수령 vs 건보료 절세 전략")
        self.assertEqual(hi["tier"], "high")
        self.assertGreaterEqual(hi["score"], 20)
        words = [h["word"] for h in hi["hits"]]
        self.assertIn("국민연금", words)
        self.assertIn("건보료", words)
        self.assertIn("절세", words)
        # 겹치는 낱말은 한 번만 센다 (국민연금 + 연금)
        r = fm.rpm_report("국민연금")
        self.assertEqual(sum(1 for h in r["hits"] if "연금" in h["word"]), 1)
        lo = fm.rpm_report("에스컬레이터 발판 끼임")
        self.assertEqual(lo["score"], 0)
        self.assertEqual(lo["tier"], "low")
        self.assertEqual(fm.rpm_score("대출 금리 비교"), 17)

    def test_rpm_rank_orders_by_score_stably(self):
        topics = [{"title": "에스컬레이터 원리"}, {"title": "국민연금 건보료 절세"},
                  {"title": "전기요금 절약"}, {"title": "주택연금 대출"}]
        ranked = fm.rpm_rank(topics)
        self.assertIn("국민연금", ranked[0]["title"])
        self.assertEqual(ranked[-1]["title"], "에스컬레이터 원리")
        self.assertEqual(fm.rpm_rank([]), [])
        # 동점이면 원래 순서 유지
        same = fm.rpm_rank([{"title": "가"}, {"title": "나"}])
        self.assertEqual([x["title"] for x in same], ["가", "나"])


# ================================================================ 공용 유틸 · 공유 보고서
class CommonSettingsAndReportTest(unittest.TestCase):
    def test_new_defaults(self):
        d = util_mod.DEFAULT_SETTINGS
        self.assertTrue(d["autoCommentReply"])
        self.assertEqual(d["commentReplyMaxPerRun"], 3)
        self.assertTrue(d["goldenPublishAuto"])
        self.assertEqual(d["paidExplainBudgetWon"], 2000)
        self.assertTrue(d["autoPlaylist"])
        self.assertTrue(d["benchmarkQueue"])
        self.assertTrue(d["autoSelfQa"])
        for k in ("autoCommentReply", "commentReplyMaxPerRun", "goldenPublishAuto",
                  "paidExplainBudgetWon", "autoPlaylist", "benchmarkQueue", "autoSelfQa"):
            self.assertIn(k, d)

    def test_share_report_includes_v2357_fields(self):
        f15 = {"ok": False, "issues": ["질문 없음"], "line": "⚠ [첫 15초 게이트] 질문 없음"}
        ab = [{"id": "A", "title": "t", "thumbnailLines": ["a", "b"]}]
        rep = share_mod.build_report(result={
            "title": "제목", "mode": "health", "preset": "curiosity", "duration": 500,
            "scenes": 10, "first15Gate": f15, "abSets": ab,
            "shortsFunnel": {"endLine": "뒷원리는 아래 관련 동영상"},
            "playlistAuto": {"added": True, "playlist": "일상·도시 원리"},
            "structure": "A→B→C 원리"}, logs=[], pid="pid2357")
        self.assertEqual(rep["first15Gate"]["ok"], False)
        self.assertEqual(len(rep["abSets"]), 1)
        self.assertEqual(rep["structure"], "A→B→C 원리")
        self.assertEqual(rep["playlistAuto"]["playlist"], "일상·도시 원리")
        self.assertTrue(any("[첫 15초 게이트]" in w for w in rep["warnings"]))
        self.assertIn("shortsFunnel", rep)
        self.assertTrue(rep["selfQaPass"])


# ================================================================ ⑭ 0원 자체 AI 눈 검수
class VisionQATest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2357_vqa_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.a = _picture(os.path.join(self.td, "a.jpg"), seed=11)
        self.b = _picture(os.path.join(self.td, "b.jpg"), seed=12)

    def test_parse_qa_json_variants(self):
        d = vqa.parse_qa_json('{"pass": true, "issues": [], "summary": "문제 없음"}')
        self.assertTrue(d["pass"])
        self.assertEqual(d["issues"], [])
        d2 = vqa.parse_qa_json('```json\n{"pass": false, "issues": ["침대 사진 오매칭", "글자 겹침"], "summary": "주의"}\n```')
        self.assertFalse(d2["pass"])
        self.assertEqual(len(d2["issues"]), 2)
        d3 = vqa.parse_qa_json("pass=false 인데 issues 에 백지 있음")
        self.assertFalse(d3["pass"])
        d4 = vqa.parse_qa_json("문제없습니다. 깔끔합니다.")
        self.assertTrue(d4["pass"])
        self.assertIsNone(vqa.parse_qa_json(""))
        self.assertIsNone(vqa.parse_qa_json("음 그냥 글"))

    def test_qa_images_pass_and_fail_with_mock(self):
        seen = {}

        def gen_ok(prompt, parts):
            seen["prompt"] = prompt
            seen["n"] = len(parts)
            return '{"pass": true, "issues": [], "summary": "썸네일·대표 컷 모두 주제와 맞음"}'
        r = vqa.qa_images([self.a, self.b], title=TITLE, texts=[GOOD_TEXT],
                          settings={"autoSelfQa": True}, generator=gen_ok)
        self.assertTrue(r["pass"])
        self.assertEqual(r["source"], "gemini")
        self.assertEqual(r["checked"], 2)
        self.assertIn("15층 엘리베이터", seen["prompt"])
        self.assertIn("자체 검수: 합격", vqa.qa_line(r))

        def gen_bad(prompt, parts):
            return '{"pass": false, "issues": ["침대 사진 오매칭", "글자 잘림"], "summary": "주의"}'
        r2 = vqa.qa_images([self.a], title=TITLE, settings={}, generator=gen_bad)
        self.assertFalse(r2["pass"])
        self.assertIn("침대 사진 오매칭", r2["issues"])
        self.assertEqual(vqa.qa_line(r2), "자체 검수: 주의 (침대 사진 오매칭, 글자 잘림)")

    def test_qa_no_keys_error_and_off_fallbacks_never_crash(self):
        r = vqa.qa_images([self.a], title=TITLE, settings={})
        self.assertTrue(r["pass"])
        self.assertEqual(r["source"], "no-key")
        self.assertIn("무료 Gemini 키", r["summary"])

        def boom(prompt, parts):
            raise RuntimeError("quota")
        r2 = vqa.qa_images([self.a], title=TITLE, settings={}, generator=boom)
        self.assertTrue(r2["pass"])
        self.assertEqual(r2["source"], "error")
        self.assertIn("숫자 검수", r2["summary"])
        r3 = vqa.qa_images([self.a], title=TITLE, settings={}, generator=lambda p, q: "???")
        self.assertTrue(r3["pass"])
        self.assertEqual(r3["source"], "unparsed")
        r4 = vqa.qa_images([self.a], title=TITLE, settings={"autoSelfQa": False}, generator=boom)
        self.assertTrue(r4["pass"])
        self.assertEqual(r4["source"], "off")
        r5 = vqa.qa_images([], title=TITLE, settings={})
        self.assertTrue(r5["pass"])
        self.assertEqual(r5["source"], "no-images")
        self.assertFalse(vqa.enabled({"autoSelfQa": False}))
        self.assertTrue(vqa.enabled({}))

    def test_contact_sheet_and_episode_logs(self):
        cs = vqa.make_contact_sheet([self.a, self.b], os.path.join(self.td, "cs.jpg"))
        self.assertTrue(cs and os.path.isfile(cs))
        self.assertFalse(qg.is_blank_image(cs))
        folder = os.path.join(self.td, "ep")
        imdir = os.path.join(folder, "images")
        os.makedirs(imdir, exist_ok=True)
        shutil.copyfile(self.a, os.path.join(folder, "썸네일.png"))
        shutil.copyfile(self.a, os.path.join(imdir, "scene_01.jpg"))
        shutil.copyfile(self.b, os.path.join(imdir, "scene_02.jpg"))
        logs, got = [], {}

        def gen(prompt, parts):
            got["parts"] = len(parts)
            return '{"pass": true, "issues": [], "summary": "깨끗함"}'
        r = vqa.qa_episode(folder=folder, title=TITLE, texts=[GOOD_TEXT], settings={},
                           generator=gen, log=logs.append)
        self.assertTrue(r["pass"])
        self.assertGreaterEqual(got["parts"], 2)       # 썸네일 + 콘택트시트
        self.assertTrue(any("자체 검수: 합격" in m for m in logs))
        self.assertTrue(os.path.isfile(os.path.join(folder, "자체검수_콘택트시트.jpg")))

    def test_share_report_has_self_qa_fields(self):
        rep = share_mod.build_report(result={
            "title": "제목", "mode": "health", "preset": "curiosity", "duration": 480,
            "scenes": 8, "selfQaPass": False, "selfQaIssues": ["침대 사진"],
            "selfQaSummary": "오매칭 1건", "selfQa": {"pass": False, "issues": ["침대 사진"],
                                                      "summary": "오매칭 1건"}},
            logs=[], pid="pid2357qa")
        self.assertFalse(rep["selfQaPass"])
        self.assertEqual(rep["selfQaIssues"], ["침대 사진"])
        self.assertEqual(rep["selfQaSummary"], "오매칭 1건")
        self.assertTrue(any("[자체 검수]" in w for w in rep["warnings"]))
        self.assertIn("selfQa", rep)


if __name__ == "__main__":
    unittest.main()
