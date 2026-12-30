# -*- coding: utf-8 -*-
"""v2.3.41 — 헬마드 공식·참여형 대본 엔진 · 교과서체 금지 · 3축 로테이션 큐 · 다채널 프로필 ·
수익화 6기능 · 원격 1줄 제작 · 표시 이름 '영상공장'.

성재님 2026-12-24 — `"전부 프로그램이 일하도록 기능넣고 너는지시만해"` · `"교과서읽기식말고."` ·
`"두채널제작하고 업로드하는데 문제 없도록. 추가채널도생길수있고"` · `"수익이 나오기위한모든 기능 넣어 영상창고에"`

    python -m unittest tests.test_v2341 -v
"""
import importlib.util
import json
import os
import py_compile
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import channels as ch_mod       # noqa: E402
from engine import golden_axes as gx        # noqa: E402
from engine import helmand as hm            # noqa: E402
from engine import monetization as mon      # noqa: E402
from engine import remote_cmd as rc         # noqa: E402
from engine import util as util_mod         # noqa: E402
from engine import version as version_mod   # noqa: E402


GOOD_MONEY = [
    {"text": "국민연금공단 기준, 조기수령하면 한 달에 12만 원이 깎입니다. 잠깐만요, 자 계산 딱 해볼까요?"},
    {"text": "첫째, 조기수령입니다. 예를 들어 월 100만 원 받는 분이 5년 먼저 받으면 1년에 120만 원, "
             "10년이면 1,200만 원 차이가 납니다."},
    {"text": "둘째, 피부양자 기준입니다. 주변에서도 꾀 많이들 헷갈려 하시는 게 이 부분인데요. "
             "소득 기준을 넘으면 월 7만 원씩 보험료가 붙습니다."},
    {"text": "셋째, 기초연금 소득인정액입니다. 10년 기준으로 계산하면 차이가 훨씬 커집니다."},
    {"text": "원리는 샘물이 새는 것과 같습니다. 그래서 오늘 확인할 것은 바로 기준입니다. "
             "다음 편은 건강보험료, 이 재생목록에 담아 두었습니다."},
]


# ---------------------------------------------------------------- ① 헬마드 공식 · 참여형 대본 엔진
class HelmandFormulaTest(unittest.TestCase):
    def test_axes_factcheck_guard(self):
        self.assertEqual(set(hm.AXIS_KEYS), {"health", "money", "home"})
        self.assertEqual(hm.normalize_axis("연금"), "money")
        self.assertEqual(hm.normalize_axis("가전"), "home")
        self.assertEqual(hm.normalize_axis("", default="health"), "health")
        self.assertEqual(hm.axis_of("국민연금 조기수령 손해 5가지"), "money")
        self.assertEqual(hm.axis_of("무릎이 아플 때 스쿼트 자세"), "health")
        for ax in ("money", "home", "health"):
            note = hm.factcheck_note(ax)
            self.assertIn("예시", note)
        self.assertIn("2026", hm.factcheck_note("money"))
        self.assertTrue(hm.FACTCHECK_SHORT["money"])
        self.assertIn("원금", hm.MONEY_CAUTION)
        self.assertIn("확정 수익", hm.MONEY_CAUTION)

    def test_prompt_blocks(self):
        for ax in ("money", "home", "health"):
            fb = hm.formula_block(ax, 9)
            for w in ("권위 후킹", "3~5단계", "공감 한 마디", "원리 한 줄", "첫 15초", "엔딩",
                      "재생목록", "교과서", "사실 검증 가드"):
                self.assertIn(w, fb, (ax, w))
        self.assertIn("교과서", hm.story_tone_block())
        self.assertIn("교과서", hm.script_rules("money", 9))
        self.assertIn("인사말", hm.script_rules("money", 9))
        self.assertIn("재생목록", hm.script_rules("money", 9))
        p = hm.plan_prompt("자료", "연금 조기수령", 9, 28, preset="", axis="money")
        self.assertIn("슬라이드", p)
        self.assertIn("헬마드", p)
        self.assertIn('"slides"', p)
        self.assertIn("미드롤", hm.midroll_block(9))
        self.assertIn("완치", hm.MEDICAL_BAN)

    def test_validate_good_and_textbook(self):
        rep = hm.validate(GOOD_MONEY, axis="money", hook="한 달에 12만 원, 이걸 모르면 그냥 버립니다.")
        self.assertTrue(rep["ok"], rep)
        self.assertTrue(rep["elements"]["storyTone"])
        self.assertGreaterEqual(rep["score"], 70)
        bad = [{"text": "여러분 안녕하세요. 오늘은 국민연금에 대하여 살펴보겠습니다. ~에 따르면 다음과 같습니다. "
                        "충격적인 사실을 경악을 금치 못합니다."},
               {"text": "따라서 이 글을 읽고 도움이 되었으면 좋겠습니다. 이상 마치겠습니다."}]
        rep2 = hm.validate(bad, axis="money")
        self.assertFalse(rep2["ok"])
        self.assertTrue(rep2["textbookHits"])
        self.assertTrue(rep2["banned"])
        self.assertFalse(rep2["elements"]["authority"])
        self.assertFalse(rep2["elements"]["storyTone"])
        self.assertIn("authority", rep2["missing"])

    def test_validate_flags_missing(self):
        rep = hm.validate([{"text": "그냥 그렇습니다."}], axis="health")
        self.assertFalse(rep["ok"])
        for k in ("authority", "steps", "realMoney"):
            self.assertFalse(rep["elements"][k], k)
            self.assertIn(k, rep["missing"])
        self.assertIn("헬마드 공식", hm.report_text(rep))
        self.assertIn("헬마드", hm.formula_line("money"))

    def test_pinned_comment_checklist_and_question(self):
        steps = ["조기수령 조건", "피부양자 기준", "소득인정액", "부부 감액", "신청 기간"]
        txt = hm.build_pinned(steps, axis="money")
        self.assertIn("5줄 체크표", txt)
        self.assertEqual(len(hm.extract_numbered(txt)), 5)
        v = hm.validate_pinned(txt)
        self.assertTrue(v["ok"], v)
        self.assertEqual(v["count"], 5)
        self.assertTrue(v["hasQuestion"])
        # 설계도가 비어도 항상 5줄·질문 1줄
        fb = hm.build_pinned([], axis="health")
        self.assertEqual(len(hm.extract_numbered(fb)), 5)
        self.assertTrue(hm.validate_pinned(fb)["ok"])
        raw = "1. 조기수령 조건\n2. 피부양자 기준\n3. 소득인정액\n4. 부부 감액\n5. 신청 기간\n\n몇 번이 제일 헷갈리셨나요?"
        sp = hm.split_pinned(raw)
        self.assertEqual(len(sp["items"]), 5)
        self.assertEqual(sp["question"], "몇 번이 제일 헷갈리셨나요?")
        self.assertEqual(hm.extract_question(raw), "몇 번이 제일 헷갈리셨나요?")
        pinned = hm.finalize_pinned(raw, axis="money")
        self.assertIn("※", pinned)
        self.assertIn("몇 번이 제일 헷갈리셨나요?", pinned)
        self.assertTrue(hm.validate_pinned(pinned)["ok"])

    def test_finalize_meta(self):
        meta = {"titles": [], "thumbnail_lines": [], "description": "설명", "pinned_comment": "",
                "hashtags": []}
        plan = {"title": "연금 조기수령 손해 5가지", "hook": "한 달 12만 원", "category": "건강",
                "board": {"slides": [{"type": "checklist", "title": "5가지 실수",
                                       "items": ["조기수령", "피부양자 기준", "소득인정액",
                                                 "부부 감액", "신청 기간"]}]},
                "scenes": [{"no": 1, "heading": "서론"}, {"no": 2, "heading": "둘째 단계"}]}
        out = hm.finalize_meta(meta, plan, GOOD_MONEY, axis="money")
        self.assertEqual(out["helmandAxis"], "money")
        self.assertIn("저장용 5줄 체크표", out["pinned_comment"])
        self.assertEqual(len(hm.extract_numbered(out["pinned_comment"])), 5)
        self.assertTrue(hm.validate_pinned(out["pinned_comment"])["ok"])
        self.assertIn("조기수령", out["pinned_comment"])
        self.assertIn("2026", out["factCheckNote"])
        # 빈 메타여도 항상 5줄 + 질문 1줄
        out2 = hm.finalize_meta({"pinned_comment": ""}, {"title": "제목"}, [], axis="home")
        self.assertEqual(len(hm.extract_numbered(out2["pinned_comment"])), 5)
        self.assertTrue(hm.validate_pinned(out2["pinned_comment"])["ok"])


# ---------------------------------------------------------------- ② 황금 3축 로테이션 큐 강화
class GoldenAxesQueueTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2341_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self._base = util_mod.BASE
        self._out = util_mod.OUTPUT_ROOT
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "BASE", self._base),
                                 setattr(util_mod, "OUTPUT_ROOT", self._out)))

    def test_cycle_and_cursor(self):
        self.assertEqual(gx.rotation_period(), 10)
        self.assertEqual([gx.next_axis_for_cursor(i) for i in range(5)],
                         ["health", "money", "home", "health", "health"])
        cyc = gx.rotation_cycle()
        self.assertEqual(len(cyc), 10)
        # .auto_state.json 에 커서를 저장한다 (기본 채널)
        self.assertEqual(gx.load_axis_cursor(), 0)
        gx.advance_axis_cursor(1)
        self.assertEqual(gx.load_axis_cursor(), 1)
        self.assertEqual(gx.next_axis_for_cursor(gx.load_axis_cursor()), "money")
        # 채널별 상태 파일은 따로 쓴다
        self.assertEqual(gx.load_axis_cursor(channel="moneycheck"), 0)
        self.assertEqual(os.path.basename(gx.auto_state_path(channel="moneycheck")),
                         ".auto_state_moneycheck.json")
        gx.advance_axis_cursor(2, channel="moneycheck")
        self.assertEqual(gx.load_axis_cursor(channel="moneycheck"), 2)
        self.assertEqual(gx.load_axis_cursor(), 1)

    def test_axis_override_and_factcheck(self):
        got = gx.pick_topics(2, exclude=[], settings={}, axis_override="money")
        self.assertEqual([g["axis"] for g in got], ["money", "money"])
        self.assertTrue(all(g["factCheck"]["required"] for g in got))
        self.assertIn("2026", got[0]["factCheck"]["note"])
        self.assertTrue(all("연금" in g["axisLabel"] for g in got))
        one = gx.pick_topics(1, exclude=[], settings={}, axis_override="home")
        self.assertEqual(one[0]["axis"], "home")
        rec = gx.next_recommendation(settings={}, channel="moneycheck")
        self.assertEqual(rec["cycle"], 10)
        self.assertIn("title", rec)
        line = gx.rotation_line({}, channel="moneycheck")
        self.assertIn("황금 3축", line)
        s = gx.summary({})
        self.assertIn("next", s)
        self.assertIn("cycle", s)
        self.assertIn("헬마드", s.get("formulaLine", ""))

    def test_used_titles_and_remember(self):
        picked = gx.pick_topics(3, exclude=[], settings={})
        gx.remember_used(picked)
        titles = gx.used_titles()
        for t in picked:
            self.assertIn(t["title"], titles)
        again = gx.pick_topics(3, exclude=list(titles), settings={})
        for t in again:
            self.assertNotIn(t["title"], titles)
        gx.remember_used(picked, channel="moneycheck")
        self.assertEqual(gx.used_titles(), titles)
        self.assertEqual(len(gx.used_titles(channel="moneycheck")), 3)


# ---------------------------------------------------------------- ③ 다채널 프로필
class ChannelsProfileTest(unittest.TestCase):
    def test_two_channel_seeds_separated(self):
        # v2.3.77 — 3호 인생사연 라디오(senior_radio) 씨드가 뒤에 추가된다 · 1·2호 설정은 그대로
        ps = ch_mod.normalize({})
        self.assertEqual([p["id"] for p in ps], ["algobomyeon", "moneycheck", "senior_radio"])
        self.assertEqual(ps[2]["no"], 3)
        self.assertEqual(ps[2]["name"], "인생사연 라디오")
        a, m = ps[0], ps[1]
        self.assertEqual(a["name"], "알고보면 TV")
        self.assertEqual(a["handle"], "@algobomyeon_tv")
        self.assertEqual(a["youtube_channel_id"], "UCDzu0AlMNMF4VlOR70bCafA")
        self.assertTrue(a["inherit_mode_tokens"])
        self.assertEqual(a["token_path"], "")
        self.assertEqual(m["no"], 2)
        self.assertEqual(m["name"], "머니체크 TV")
        self.assertEqual(m["handle"], "@moneycheck_tv")
        self.assertEqual(m["token_path"], "youtube_token_moneycheck.json")
        self.assertEqual(m["client_secrets_path"], "client_secrets_moneycheck.json")
        self.assertEqual(m["output_dir"], "머니체크TV")
        self.assertEqual(m["goldenAxes"], ["money"])
        self.assertEqual(m["axes"], ["지원금", "절세", "연금", "건강보험료"])
        self.assertIn("자문을 대체하지 않습니다", m["disclaimer"])
        self.assertTrue(m["daily_limit_guard"]["enabled"])
        self.assertEqual(m["daily_limit_guard"]["maxPerDay"], 1)
        # 1호는 기존 토큰·secret 승계 (끊김 0)
        self.assertEqual(ch_mod.token_file_name(a, "health", base_fallback="youtube_token_health.json"),
                         "youtube_token_health.json")
        self.assertEqual(ch_mod.client_file_name(a), "client_secrets.json")
        self.assertEqual(ch_mod.token_file_name(m, "health", base_fallback="youtube_token_health.json"),
                         "youtube_token_moneycheck.json")
        self.assertEqual(ch_mod.client_file_name(m), "client_secrets_moneycheck.json")
        self.assertEqual(ch_mod.state_file_name(a), ".auto_state.json")
        self.assertEqual(ch_mod.state_file_name(m), ".auto_state_moneycheck.json")
        self.assertEqual(ch_mod.history_file_name(m), "제작이력_moneycheck.json")
        self.assertEqual(ch_mod.output_dir_name(a, "health"), "health")
        self.assertEqual(ch_mod.output_dir_name(m, "health"), "머니체크TV")
        self.assertEqual(ch_mod.active_id({}), "algobomyeon")

    def test_add_select_update_and_used(self):
        s = {"geminiKeys": ["k"]}
        p3 = ch_mod.add_channel(s, {"name": "건강백과 TV", "handle": "@health_bible"})
        self.assertEqual(p3["no"], 4)            # v2.3.77 — 1·2·3호 씨드 뒤 4호
        self.assertTrue(p3["token_path"].startswith("youtube_token_"))
        self.assertTrue(p3["output_dir"])
        self.assertEqual(len(ch_mod.normalize(s)), 4)
        self.assertEqual(ch_mod.resolve_id(s, "건강백과 TV"), p3["id"])
        ch_mod.set_active(s, p3["id"])
        self.assertEqual(ch_mod.active_id(s), p3["id"])
        ch_mod.set_active(s, "algobomyeon")
        up = ch_mod.update_channel(s, "moneycheck", {"disclaimer": "테스트 면책"})
        self.assertEqual(up["disclaimer"], "테스트 면책")
        ch_mod.add_used_topics(s, "moneycheck", ["국민연금 조기수령"])
        ch_mod.add_upload_history(s, "moneycheck", {"title": "연금", "videoId": "abc"})
        mm = ch_mod.resolve(s, "moneycheck")
        self.assertEqual(mm["used_topics"], ["국민연금 조기수령"])
        self.assertEqual(mm["upload_history"][0]["videoId"], "abc")
        self.assertEqual(ch_mod.resolve(s, "algobomyeon")["used_topics"], [])
        dg = ch_mod.daily_guard(ch_mod.resolve(s, "moneycheck"))
        self.assertFalse(dg["allowed"])          # 2호 하루 1편 가드 — 오늘 이미 1건
        self.assertEqual(dg["count"], 1)
        self.assertTrue(ch_mod.daily_guard(ch_mod.resolve(s, "algobomyeon"))["allowed"])
        summ = ch_mod.summary(s)
        self.assertEqual(len(summ["channels"]), 4)
        self.assertIn("알고보면 TV", summ["line"])
        self.assertIn("머니체크 TV", summ["line"])

    def test_monetization_gauge(self):
        s = {"geminiKeys": ["k"]}
        ch_mod.set_monetization(s, "algobomyeon", subscribers=320, watch_hours=1200)
        g = ch_mod.resolve(s, "algobomyeon")["monetization"]
        self.assertEqual(g["subscribers"], 320)
        self.assertEqual(g["watchHours"], 1200.0)
        gz = mon.gauge({"id": "algobomyeon", "name": "알고보면 TV", "monetization": g})
        self.assertEqual(gz["targetSubscribers"], 1000)
        self.assertEqual(gz["targetWatchHours"], 4000)
        self.assertEqual(gz["subscribersPct"], 32.0)
        self.assertEqual(gz["watchHoursPct"], 30.0)
        self.assertFalse(gz["eligible"])
        self.assertEqual(gz["remainingSubscribers"], 680)
        self.assertIn("구독자 320/1,000", gz["line"])
        gz2 = mon.gauge({"monetization": {"subscribers": 1000, "watchHours": 4000}})
        self.assertTrue(gz2["eligible"])
        self.assertEqual(gz2["subscribersPct"], 100.0)
        # 게이지는 채널별로 분리된다
        self.assertEqual(ch_mod.resolve(s, "moneycheck")["monetization"]["subscribers"], 0)
        summ = ch_mod.summary(s)
        by = {c["id"]: c["monetization"] for c in summ["channels"]}
        self.assertEqual(by["algobomyeon"]["subscribers"], 320)
        self.assertEqual(by["moneycheck"]["subscribers"], 0)


# ---------------------------------------------------------------- ④ 수익화 6기능
class MonetizationSixTest(unittest.TestCase):
    def test_ctr_titles_and_thumbnail(self):
        title = "50~60대가 몰라서 매달 손해 보는 연금·생활비 실수 5가지"
        ctr = mon.ctr_titles(title, axis="money",
                             slides=[{"type": "big_number", "number": "월 12만 원", "label": "손해"}])
        self.assertEqual(len(ctr), 3)
        self.assertEqual([c["type"] for c in ctr], list(mon.TITLE_TYPES))
        self.assertEqual(len({c["title"] for c in ctr}), 3)
        for c in ctr:
            self.assertLessEqual(len(c["title"]), 60)
        th = mon.ctr_thumbnail_lines(title, axis="money")
        self.assertTrue(2 <= len(th) <= 3)
        for t in th:
            self.assertLessEqual(t["words"], 6)
            self.assertEqual(t["tone"], "bright_high_contrast")
        meta = {"titles": ["원래 제목"], "thumbnail_lines": [], "description": "설명"}
        plan = {"title": title, "board": {"slides": [{"type": "big_number", "number": "월 12만 원"}]}}
        out = mon.apply_ctr(meta, plan, GOOD_MONEY, axis="money")
        self.assertGreaterEqual(len(out["titles"]), 4)
        self.assertEqual(len(out["ctrTitles"]), 3)
        self.assertEqual(len(out["thumbnail_lines"]), 2)
        self.assertEqual(len(out["ctrThumbnailLines"]), 3)

    def test_midroll_guard(self):
        g = mon.midroll_guard(seconds=479)
        self.assertFalse(g["ok"])
        self.assertIn("8분", g["warn"])
        self.assertGreater(g["needChars"], 0)
        self.assertEqual(g["needSec"], 480)
        self.assertTrue(mon.midroll_guard(seconds=480)["ok"])
        self.assertTrue(mon.midroll_guard(seconds=510)["ok"])
        gc = mon.midroll_guard(chars=4400)
        self.assertTrue(gc["ok"])
        self.assertGreaterEqual(gc["seconds"], 480)
        self.assertTrue(mon.midroll_guard(chars=4000)["ok"] is False)
        self.assertIn("✓", mon.midroll_line(chars=4500))
        self.assertIn("⚠", mon.midroll_line(chars=3000))

    def test_shorts_funnel(self):
        f = mon.shorts_funnel("", "연금 조기수령 실수 5가지")
        self.assertEqual(f["placeholder"], "{MAIN_VIDEO_URL}")
        self.assertIn("{MAIN_VIDEO_URL}", f["description"])
        self.assertIn("{MAIN_VIDEO_URL}", f["comment"])
        self.assertIn("본편 전체 보기", f["description"])
        chk = " ".join(f["checklist"])
        self.assertIn("관련 동영상", chk)
        self.assertIn("쇼츠 설명란", chk)
        f2 = mon.shorts_funnel("https://youtu.be/abc123", "제목")
        self.assertIn("https://youtu.be/abc123", f2["description"])
        self.assertNotIn("{MAIN_VIDEO_URL}", f2["comment"])

    def test_affiliate_slot_and_disclosure(self):
        self.assertEqual(mon.affiliate_slot({}), "")
        self.assertEqual(mon.pinned_with_slot("체크표", {}), "체크표")
        s = {"monetization": {"affiliate": {"enabled": True, "url": "https://link.example/x",
                                            "label": "오늘의 링크"}}}
        slot = mon.affiliate_slot(s)
        self.assertIn("https://link.example/x", slot)
        self.assertIn("대가성", slot)
        self.assertIn("수수료", slot)
        out = mon.pinned_with_slot("체크표", s)
        self.assertIn("📎 안내", out)
        self.assertEqual(mon.pinned_with_slot(out, s).count("📎 안내"), 1)
        off = {"monetization": {"affiliate": {"enabled": False, "url": "x"}}}
        self.assertEqual(mon.affiliate_slot(off), "")

    def test_safety_guard(self):
        sc = mon.safety_scan("충격! 이 약은 당뇨가 완치됩니다. 확정 수익 원금 보장")
        self.assertFalse(sc["ok"])
        self.assertTrue(sc["changed"])
        self.assertIn("의료 단정", sc["kinds"])
        self.assertIn("금융 단정", sc["kinds"])
        self.assertIn("자극 표현", sc["kinds"])
        for bad in ("충격", "완치", "확정 수익", "원금 보장"):
            self.assertNotIn(bad, sc["fixed"])
        self.assertEqual(mon.safety_scan("평범한 문장입니다")["ok"], True)
        meta = {"titles": ["충격! 연금 바꾸는 법", "평범한 제목"],
                "thumbnail_lines": ["충격 반전"], "description": "완치 됩니다", "pinned_comment": "원금 보장"}
        g = mon.guard_meta(meta)
        self.assertFalse(g["report"]["ok"])
        self.assertNotIn("충격", g["meta"]["titles"][0])
        self.assertEqual(g["meta"]["titles"][1], "평범한 제목")
        self.assertNotIn("충격", g["meta"]["thumbnail_lines"][0])
        self.assertNotIn("완치", g["meta"]["description"])
        self.assertNotIn("원금 보장", g["meta"]["pinned_comment"])
        self.assertIn("완화", g["report"]["line"])


# ---------------------------------------------------------------- ⑤ 원격 1줄 제작
class RemoteOneLineTest(unittest.TestCase):
    def _build(self, **cmd):
        base = {"id": "t-1", "approved": True, "topic": "연금 조기수령 실수 5가지"}
        base.update(cmd)
        payload = json.dumps({"approved": True, "commands": [dict(base, approved=True)]},
                             ensure_ascii=False)
        cmds = rc.parse_payload(payload)
        self.assertEqual(len(cmds), 1)
        self.assertTrue(cmds[0]["approved"])
        return rc.build_request(cmds[0])

    def test_one_line_topic_defaults(self):
        req = self._build()
        self.assertEqual(req["mode"], "health")
        self.assertEqual(req["minutes"], 9)
        self.assertEqual(req["count"], 1)
        self.assertEqual(req["action"], "local")
        self.assertTrue(req["shorts"])
        self.assertTrue(req.get("oneShot"))
        self.assertEqual(req["input"], "연금 조기수령 실수 5가지")
        self.assertNotIn("upload", req)

    def test_auto_topic_words(self):
        for w in ("auto", "AUTO", "자동", "자동선택", "알아서", "random", "아무거나"):
            req = self._build(topic=w)
            self.assertEqual(req["input"], "", w)
            self.assertTrue(req.get("oneShot"), w)

    def test_channel_id_passthrough(self):
        req = self._build(channel_id="moneycheck")
        self.assertEqual(req["channelId"], "moneycheck")
        req2 = self._build(channelId="moneycheck")
        self.assertEqual(req2["channelId"], "moneycheck")

    def test_one_shot_kind_alias(self):
        for kind in ("one", "one_shot", "oneshot", "helmand", "make"):
            req = self._build(kind=kind)
            self.assertEqual(req["mode"], "health", kind)
            self.assertEqual(req["minutes"], 9, kind)
            self.assertTrue(req.get("oneShot"), kind)


# ---------------------------------------------------------------- ⑥ 서버 연결 · 정적 검사
class ServerWiringTest(unittest.TestCase):
    def _server(self, tmp, settings=None):
        spec = importlib.util.spec_from_file_location("srv_v2341", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(tmp, "설정.json")
        util_mod.BASE = tmp
        util_mod.OUTPUT_ROOT = os.path.join(tmp, "영상")
        srv.util = util_mod
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            settings or {"geminiKeys": ["k"], "mode": "health"})
        return srv

    def test_python_compiles(self):
        targets = [os.path.join(ROOT, "서버.py"), os.path.join(ROOT, "build_release.py")]
        eng = os.path.join(ROOT, "engine")
        targets += [os.path.join(eng, f) for f in os.listdir(eng) if f.endswith(".py")]
        for p in targets:
            py_compile.compile(p, doraise=True)

    def test_inline_js_syntax_node_check(self):
        node = shutil.which("node")
        for cand in ("/workspace/tools/node-v22.14.0-linux-x64/bin/node",):
            if not node and os.path.exists(cand):
                node = cand
        if not node:
            self.skipTest("node 없음 — JS 문법 검사 건너뜀")
        import re
        import subprocess
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        blocks = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
        self.assertTrue(blocks)
        td = tempfile.mkdtemp(prefix="hm2341_js_")
        self.addCleanup(shutil.rmtree, td, True)
        for i, b in enumerate(blocks):
            if not b.strip():
                continue
            fp = os.path.join(td, "b%d.js" % i)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(b)
            r = subprocess.run([node, "--check", fp], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (i, r.stderr[:500]))
        self.assertNotIn("알고보면 스튜디오", html)
        self.assertIn("<title>영상공장", html)

    def test_server_and_ui_wiring(self):
        srv = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("from engine import channels as channels_mod", "from engine import helmand as helmand_mod",
                  "from engine import monetization as mon_mod", 'p == "/api/channels"',
                  "channels_mod.summary(s)", "helmand_mod.validate(scenes", "mon_mod.midroll_guard(",
                  'meta["shortsFunnel"] = mon_mod.shorts_funnel(', 'p == "/api/youtube/status"',
                  "영상공장 v%s", "channelId"):
            self.assertIn(w, srv, w)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("영상<span>공장</span>", 'id="channelSel"', 'id="channelGauge"', 'id="axesNext"',
                  "function renderChannels", "activeChannelId()", "/api/channels", "gaugeSubs",
                  "헬마드 공식", "openSettings()"):
            self.assertIn(w, html, w)
        upd = open(os.path.join(ROOT, "engine", "updater.py"), encoding="utf-8").read()
        self.assertIn(".auto_state_", upd)
        self.assertIn("제작이력_", upd)
        br = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
        self.assertIn(".auto_state_", br)

    def test_make_meta_health_monetization(self):
        td = tempfile.mkdtemp(prefix="hm2341_meta_")
        self.addCleanup(shutil.rmtree, td, True)
        srv = self._server(td, settings={"geminiKeys": ["k"], "mode": "health",
                                         "monetization": {"affiliate": {
                                             "enabled": True, "url": "https://link.example/a",
                                             "label": "제휴 링크"}}})
        meta_json = json.dumps({
            "titles": ["충격! 연금 조기수령 손해 5가지", "대체 제목"],
            "phrases": [], "thumbnail_lines": ["연금 손해 5가지"], "thumbnail_alt_lines": [],
            "thumbnail_tag": "연금", "thumbnail_subject": "조기수령",
            "description": "국민연금 조기수령은 완치가 아니라 관리입니다. 원금 보장 표현은 쓰지 않습니다.",
            "hashtags": ["#연금", "#국민연금"], "tags": ["연금", "조기수령"],
            "references": [], "playlist": "연금 시리즈",
            "pinned_comment": "1. 조기수령 조건\n2. 피부양자 기준\n3. 소득인정액\n4. 부부 감액\n5. 신청 기간\n\n몇 번이 제일 헷갈리셨나요?",
        }, ensure_ascii=False)

        class FakeG(object):
            def generate(self, *a, **k):
                return meta_json

        plan = {"title": "연금 조기수령 손해 5가지", "hook": "한 달 12만 원이 그냥 나갑니다.",
                "category": "경제", "scenes": [{"no": 1, "heading": "서론"}],
                "board": {"slides": [{"type": "big_number", "number": "월 12만 원"}]}}
        with mock.patch.object(srv, "_script_gemini", return_value=FakeG()):
            meta = srv._make_meta({"geminiKeys": ["k"], "mode": "health",
                                   "monetization": {"affiliate": {
                                       "enabled": True, "url": "https://link.example/a",
                                       "label": "제휴 링크"}}},
                                  plan, GOOD_MONEY, {}, 9, mode="health", preset="", axis="money")
        # CTR 3안 + 원래 제목
        self.assertEqual(len(meta["ctrTitles"]), 3)
        self.assertGreaterEqual(len(meta["titles"]), 4)
        self.assertTrue(1 <= len(meta["thumbnail_lines"]) <= 3)
        self.assertEqual(len(meta["ctrThumbnailLines"]), 3)
        # 안전 가드 — '충격' 제거
        for t in meta["titles"]:
            self.assertNotIn("충격", t)
        self.assertTrue(meta["safetyReport"]["ok"] is False)
        # 헬마드 고정댓글 5줄 체크표 + 질문 + 제휴 슬롯(대가성 표기)
        self.assertIn("저장용 5줄 체크표", meta["pinned_comment"])
        self.assertEqual(len(hm.extract_numbered(meta["pinned_comment"])), 5)
        self.assertIn("몇 번이 제일 헷갈리셨나요?", meta["pinned_comment"])
        self.assertIn("📎 안내", meta["pinned_comment"])
        self.assertIn("대가성", meta["pinned_comment"])
        self.assertIn("2026", meta["factCheckNote"])
        self.assertEqual(meta["helmandAxis"], "money")

    def test_make_meta_history_untouched(self):
        td = tempfile.mkdtemp(prefix="hm2341_meta2_")
        self.addCleanup(shutil.rmtree, td, True)
        srv = self._server(td, settings={"geminiKeys": ["k"], "mode": "history"})
        meta_json = json.dumps({"titles": ["임꺽정"], "phrases": [], "thumbnail_lines": ["임꺽정"],
                                "thumbnail_alt_lines": [], "thumbnail_tag": "조선",
                                "thumbnail_subject": "의적", "description": "설명",
                                "hashtags": ["#역사"], "tags": ["역사"], "references": [],
                                "playlist": "역사", "pinned_comment": "생각은 어떠신가요?"},
                               ensure_ascii=False)

        class FakeG(object):
            def generate(self, *a, **k):
                return meta_json

        with mock.patch.object(srv, "_script_gemini", return_value=FakeG()):
            meta = srv._make_meta({"geminiKeys": ["k"]},
                                  {"title": "임꺽정", "hook": "", "category": "역사", "scenes": []},
                                  [{"text": "대본"}], {}, 5, mode="history", preset="")
        self.assertNotIn("ctrTitles", meta)
        self.assertNotIn("safetyReport", meta)
        self.assertEqual(meta["pinned_comment"], "생각은 어떠신가요?")

    def test_start_auto_batch_cursor_rotation_and_channel(self):
        td = tempfile.mkdtemp(prefix="hm2341_batch_")
        self.addCleanup(shutil.rmtree, td, True)
        srv = self._server(td)

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                self.target, self.args = target, args

            def start(self):
                return None

        with mock.patch.object(srv.threading, "Thread", DummyThread), \
                mock.patch.object(srv.topics_mod, "remember_topics", return_value=None), \
                mock.patch.object(srv.auto_mod, "history_titles", return_value=[]):
            c1, o1 = srv.start_auto_batch({"count": 1, "mode": "health", "action": "local"})
            srv.RUNNING["id"] = None
            c2, o2 = srv.start_auto_batch({"count": 1, "mode": "health", "action": "local"})
            srv.RUNNING["id"] = None
            c3, o3 = srv.start_auto_batch({"count": 1, "mode": "health", "action": "local",
                                           "channelId": "moneycheck"})
            srv.RUNNING["id"] = None
        self.assertEqual((c1, c2, c3), (200, 200, 200), (o1, o2, o3))
        self.assertEqual(o1["topics"][0]["axis"], "health")
        self.assertEqual(o2["topics"][0]["axis"], "money")
        self.assertTrue(o2["topics"][0].get("factCheck", {}).get("required"))
        self.assertEqual(o3["topics"][0]["axis"], "money")
        b = srv.BATCHES[o3["id"]]
        self.assertEqual(b.base.get("channelId"), "moneycheck")
        self.assertEqual(b.episodes[0]["axis"], "money")
        self.assertTrue(b.episodes[0]["factCheck"].get("required"))
        self.assertIn("채널: 2호 머니체크 TV", "\n".join(b.logs))
        self.assertTrue(os.path.exists(os.path.join(td, ".auto_state_moneycheck.json")))
        self.assertTrue(os.path.exists(os.path.join(td, ".auto_state.json")))
        # 2호 usedTopics · 상태가 채널별로 기록된다
        tk = [t["title"] for t in o3["topics"]]
        self.assertIn(tk[0], gx.used_titles(channel="moneycheck"))

    def test_version_readme(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 41))
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.41 자세히", readme)
        self.assertIn("헬마드", readme)
        self.assertIn("영상공장", readme)
        self.assertIn("머니체크 TV", readme)


if __name__ == "__main__":
    unittest.main()
