# -*- coding: utf-8 -*-
"""v2.3.77 — ⚡ 인생사연 라디오 프리셋 + 유튜브 본편 4대 알고리즘 공식 + 쇼츠(9:16) 하단 UI 안전 구역 (0원).

    python -m unittest tests.test_v2377 -v

성재님 지시(`"이 모든 걸 기능으로 장착"` · `"유튜브 알고리즘을 잘 타는 게 핵심이야"`)로:
  ① 3호 채널 「인생사연 라디오」(`senior_radio`) 프로필 — story · senior · shorts False · freeOnly · Gemini Charon.
  ② 0초 인사 금지 + 첫 10초 핵심 갈등/대사 훅 — 프롬프트 규칙 강제 + `opening_fix` 자동 교정 + `hook10_report`.
  ③ 15~20분 리텐션 구조 — 4분·8분·12분 갈등/반전 비트 3회 + `retention_report` + 엔딩 공감 질문 1줄
     ("여러분이라면 어떻게 하셨을까요?") → 첫 댓글 자동 등록(`commentThreads.insert`, v2.3.74 흐름 재사용).
  ④ 시니어 CTR 썸네일(`compact_ctr_lines` story 모드 확장 · 노란 #FFD400/흰 고대비) + 시니어 큰 자막 프리셋(70px·14자·외곽선 4px).
  ⑤ 설명란 창작/각색 고지 깔끔 1줄(`SENIOR_NOTICE` · 중복 0).
  ⑥ [긴급] 성재님 10:37 폰 캡처 적발 — 유튜브 Shorts UI(@채널명·제목·AI 배지·관련 동영상)와 겹치던 하단 자막을
     화면 위 62%(아래 38% 여백)로 올림 — shorts.py · cutaway_anim.py · shorts_hook.py · subtitle.py 전 경로.
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image, ImageChops           # noqa: E402

from engine import auto as auto_mod         # noqa: E402
from engine import channels as ch_mod       # noqa: E402
from engine import cutaway_anim as ca       # noqa: E402
from engine import formats as fmts          # noqa: E402
from engine import script as script_mod     # noqa: E402
from engine import shorts as shorts_mod     # noqa: E402
from engine import shorts_hook as sh        # noqa: E402
from engine import shorts_safe as ss_safe   # noqa: E402
from engine import story as story_mod       # noqa: E402
from engine import subtitle as sub_mod      # noqa: E402
from engine import version as version_mod   # noqa: E402

QUESTION = "여러분이라면 어떻게 하셨을까요?"


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server(name="srv_v2377"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


class FakeGemini:
    """v2.3.77 — 서버 메타 시험용 대역(네트워크·유료 API 0회)."""

    prompts = []

    def __init__(self, keys=None, log=print):
        self.log = log

    def generate(self, prompt, **kw):
        FakeGemini.prompts.append(prompt)
        if "업로드 세트" in prompt:
            return json.dumps({
                "titles": ["퇴직금 2억을 나눠주고 후회한 날", "숫자형 2억", "호기심형 그날 밤", "반전형 마지막 줄"],
                "thumbnail_lines": ["퇴직금 2억을 나눠주고 후회한 그날의 진실",
                                    "아내가 쓰러진 날 아무도 오지 않았습니다"],
                "thumbnail_alt_lines": ["며느리의 계산기가 놓인 식탁 위의 서류"],
                "description": "아버지의 이야기입니다.",
                "hashtags": ["#인생사연", "#시니어", "#가족"],
                "tags": ["인생사연", "노후"],
                "playlist": "인생사연 라디오",
                "pinned_comment": "여러분의 생각은 어떠신가요?",
            }, ensure_ascii=False)
        return "{}"


# ================================================================ ① 버전 · 문서 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2377_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 77))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertIn(cur, str(v.get("zipFallback") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("인생사연 라디오", "senior_radio", "0초 인사", "여러분이라면 어떻게 하셨을까요",
                     "4분", "8분", "12분", "하단 UI 안전 구역", "shorts_safe", "62%"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("v2.3.77 (2026-12-30)", readme)
        self.assertIn("## v2.3.77 자세히", readme)


# ================================================================ ② 3호 채널 프로필 (인생사연 라디오)
class SeniorChannelTest(unittest.TestCase):
    def test_three_channels_seeded(self):
        ps = ch_mod.normalize({})
        ids = [p["id"] for p in ps]
        self.assertEqual(ids, ["algobomyeon", "moneycheck", "senior_radio"])
        by = {p["id"]: p for p in ps}
        s = by["senior_radio"]
        self.assertEqual(s["no"], 3)
        self.assertEqual(s["name"], "인생사연 라디오")
        self.assertEqual(s["mode"], "story")
        self.assertEqual(s["defaultPreset"], "senior")
        self.assertEqual(s["defaultFormat"], "story")
        self.assertIs(s["shorts"], False)
        self.assertIs(s["freeOnly"], True)
        self.assertEqual(s["voiceEngine"], "typecast")
        self.assertEqual(s["typecastVoiceId"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(s["typecastModel"], "ssfm-v30")
        self.assertEqual(s["typecastTempo"], 0.9)
        self.assertEqual(s["token_path"], "youtube_token_senior_radio.json")
        self.assertEqual(s["client_secrets_path"], "client_secrets_senior_radio.json")
        self.assertFalse(s["inherit_mode_tokens"])

    def test_existing_channels_untouched(self):
        by = {p["id"]: p for p in ch_mod.normalize({})}
        self.assertEqual(by["algobomyeon"]["defaultPreset"], "curiosity")
        self.assertEqual(by["algobomyeon"]["defaultFormat"], "curiosity")
        self.assertTrue(by["algobomyeon"]["inherit_mode_tokens"])
        self.assertEqual(by["algobomyeon"]["token_path"], "")
        self.assertEqual(by["moneycheck"]["defaultPreset"], "squat")
        self.assertEqual(by["moneycheck"]["defaultFormat"], "moneycheck")
        self.assertEqual(by["moneycheck"]["token_path"], "youtube_token_moneycheck.json")
        self.assertEqual(by["moneycheck"]["client_secrets_path"], "client_secrets_moneycheck.json")
        # 채널 고정 포맷(health) 판정에 senior_radio 가 끼어들지 않는다
        self.assertEqual(fmts.channel_format("senior_radio", "인생사연 라디오", "", ""), "")

    def test_existing_settings_migrate_without_touching_data(self):
        raw = {"channels": [
            {"id": "algobomyeon", "name": "알고보면 TV", "used_topics": ["기존 주제"]},
            {"id": "moneycheck", "name": "머니체크 TV", "defaultPreset": "squat"}]}
        ps = ch_mod.normalize(raw)
        by = {p["id"]: p for p in ps}
        self.assertIn("senior_radio", by)
        self.assertEqual(by["senior_radio"]["no"], 3)
        self.assertEqual(by["algobomyeon"]["used_topics"], ["기존 주제"])
        self.assertEqual(by["moneycheck"]["defaultPreset"], "squat")
        self.assertEqual([p["id"] for p in ps], ["algobomyeon", "moneycheck", "senior_radio"])

    def test_resolve_summary_and_production_defaults(self):
        s = {"channels": ch_mod.normalize({})}
        for ref in ("senior_radio", "인생사연 라디오", "youtube_token_senior_radio.json"):
            self.assertEqual(ch_mod.resolve(s, ref)["id"], "senior_radio")
        sm = ch_mod.summary(s)
        by = {c["id"]: c for c in sm["channels"]}
        self.assertEqual(by["senior_radio"]["defaultPreset"], "senior")
        self.assertIs(by["senior_radio"]["shorts"], False)
        self.assertIs(by["senior_radio"]["freeOnly"], True)
        # v2.3.88 — 성우 절대 고정: Typecast Yongsik · ssfm-v30 · tempo 0.9 · smart
        self.assertEqual(by["senior_radio"]["voiceEngine"], "typecast")
        self.assertEqual(by["senior_radio"]["geminiVoice"], "")
        self.assertEqual(by["senior_radio"]["typecastVoiceId"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(by["senior_radio"]["typecastModel"], "ssfm-v30")
        self.assertEqual(by["senior_radio"]["typecastTempo"], 0.9)
        self.assertIn("3호 인생사연 라디오", sm["line"])
        d = ch_mod.production_defaults(by["senior_radio"])
        self.assertEqual(d, {"mode": "story", "preset": "senior", "shorts": False,
                             "freeOnly": True, "voiceEngine": "typecast",
                             "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
                             "typecastModel": "ssfm-v30", "typecastTempo": 0.9,
                             "typecastEmotion": "smart"})
        # 기존 1호는 모드·프리셋만 (동작 변화 없음)
        self.assertEqual(ch_mod.production_defaults(ch_mod.resolve(s, "algobomyeon")),
                         {"mode": "health", "preset": "curiosity"})

    def test_editable_fields(self):
        for k in ("shorts", "freeOnly", "voiceEngine", "geminiVoice"):
            self.assertIn(k, ch_mod._EDITABLE)


# ================================================================ ③ senior 프리셋 · 0초 훅 · 4/8/12분 비트 · 엔딩 질문
class SeniorRulesTest(unittest.TestCase):
    def test_preset_registered(self):
        self.assertEqual(story_mod.normalize_preset("senior", "story"), "senior")
        self.assertEqual(story_mod.normalize_preset("인생사연 라디오", "story"), "senior")
        self.assertEqual(story_mod.normalize_preset("시니어 라디오", "story"), "senior")
        self.assertTrue(story_mod.is_senior_preset("senior"))
        self.assertTrue(story_mod.is_senior("story", "senior"))
        self.assertFalse(story_mod.is_senior("history", "senior"))
        keys = [p["key"] for p in story_mod.preset_list("story")]
        self.assertIn("senior", keys)
        self.assertIn("issue", keys)
        self.assertTrue(story_mod.topic_hints("story", "senior"))
        self.assertIn("퇴직금 2억", story_mod.thumbnail_hint("story", preset="senior"))

    def test_script_rules_opening_hook_ban_and_long_form(self):
        r = story_mod.script_rules("story", "senior", minutes=15)
        self.assertIn("0초 인사 금지", r)
        self.assertIn("안녕하세요", r)
        self.assertIn("오늘은", r)
        self.assertIn("첫 1~2문장(0~10초)", r)
        self.assertIn("4분", r)
        self.assertIn("8분", r)
        self.assertIn("12분", r)
        self.assertIn("최소 3회", r)
        self.assertIn(QUESTION, r)
        self.assertIn("인생사연 라디오", r)
        # issue 프리셋도 0초 인사 금지는 항상 붙는다
        i5 = story_mod.script_rules("story", "issue", minutes=5)
        self.assertIn("0초 인사 금지", i5)
        self.assertNotIn("15~20분 리텐션", i5)
        # 12분 이상 story(issue·business)는 중장편 리텐션 비트 + 엔딩 질문이 붙는다
        i15 = story_mod.script_rules("story", "issue", minutes=15)
        self.assertIn("15~20분 리텐션", i15)
        self.assertIn(QUESTION, i15)

    def test_retention_beats(self):
        self.assertEqual(story_mod.retention_beats(15), [4.0, 8.0, 12.0])
        self.assertEqual(story_mod.retention_beats(18), [4.0, 8.0, 12.0])
        self.assertEqual(story_mod.retention_beats(20), [4.0, 8.0, 12.0])
        self.assertEqual(len(story_mod.retention_beats(12)), 3)
        self.assertEqual(story_mod.retention_beats(12), [3.0, 6.0, 9.0])
        self.assertEqual(story_mod.retention_beats(5), [])
        self.assertEqual(story_mod.retention_beats(None), [])
        self.assertEqual(story_mod.retention_rules(5), "")
        self.assertIn("12분", story_mod.retention_rules(15))
        self.assertIn("알고 보니", story_mod.retention_rules(15))

    def test_opening_greeting_fix_and_report(self):
        hook = '"아버지, 그 돈은 이제 우리 거예요." 퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.'
        self.assertEqual(story_mod.opening_greeting("안녕하세요, 오늘은 아버지 이야기입니다."), "안녕하세요")
        self.assertEqual(story_mod.opening_greeting("오늘은 아버지의 사연을 들려드릴게요."), "오늘은")
        self.assertEqual(story_mod.opening_greeting(hook), "")
        scenes = [{"text": "안녕하세요. 오늘은 아버지 사연을 들려드릴게요. " + hook},
                  {"text": "그런데 그날 밤 전화가 또 울렸습니다."}]
        rep = story_mod.opening_report(scenes)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["greeting"], "안녕하세요")
        fx = story_mod.opening_fix(scenes)
        self.assertTrue(fx["fixed"])
        self.assertTrue(fx["ok"])
        self.assertIn("안녕하세요", fx["removed"])
        self.assertEqual(fx["scenes"][0]["text"], hook)
        # 이미 훅으로 시작하면 그대로
        same = story_mod.opening_fix([{"text": hook}, {"text": "둘째."}])
        self.assertFalse(same["fixed"])
        self.assertEqual(same["scenes"][0]["text"], hook)
        # 원본 리스트는 건드리지 않는다
        self.assertIn("안녕하세요", scenes[0]["text"])

    def test_hook10_and_retention_report(self):
        hk = story_mod.hook10_report([{"text": '"아버지, 그 돈은 이제 우리 거예요." 퇴직금 2억이 사라졌습니다.'}])
        self.assertTrue(hk["ok"])
        self.assertTrue(hk["quote"])
        self.assertTrue(hk["number"])
        bad = story_mod.hook10_report([{"text": "오늘은 날씨가 아주 좋았습니다. 바람도 잔잔했습니다."}])
        self.assertFalse(bad["ok"])
        # 앞·중간·뒤 세 구간에 비트가 골고루 있으면 통과
        scenes = [{"text": "가" * 80 + " 그런데 그날 밤 전화가 울렸습니다."},
                  {"text": "나" * 80 + " 하지만 알고 보니 아들은 알고 있었습니다."},
                  {"text": "다" * 80 + " 그 순간 모든 것이 뒤집혔습니다."}]
        rep = story_mod.retention_report(scenes, 15)
        self.assertTrue(rep["ok"])
        self.assertGreaterEqual(rep["count"], 3)
        self.assertTrue(all(p >= 1 for p in rep["parts"]))
        # 몰려 있으면 실패
        stuck = [{"text": "그런데 하지만 그러나 " * 20 + "가" * 200}]
        self.assertFalse(story_mod.retention_report(stuck, 15)["ok"])
        self.assertFalse(story_mod.retention_report([], 15)["ok"])

    def test_ending_question_and_first_comment(self):
        scenes = [{"text": "마지막 장면입니다."},
                  {"text": "그날의 선택은 오래 남았습니다. " + QUESTION + " 그 선택을 댓글로 들려주세요. 다음 사연에서 이어집니다."}]
        q = story_mod.ending_question(scenes)
        self.assertEqual(q, QUESTION)   # 질문 문장 1줄만 첫 댓글에 그대로
        # 질문이 없으면 기본 질문
        self.assertEqual(story_mod.ending_question([{"text": "그냥 끝났습니다."}]), story_mod.SENIOR_QUESTION_LINE)
        c = story_mod.first_comment("story", "제목", "https://youtu.be/x", "senior", question=QUESTION)
        self.assertIn(QUESTION, c)
        self.assertIn("댓글", c)
        self.assertNotIn("구독", c)
        c2 = story_mod.first_comment("story", "제목", "https://youtu.be/x", "senior")
        self.assertIn(QUESTION, c2)
        # 기존 issue 프리셋 댓글은 그대로(질문 문구 없음)
        c3 = story_mod.first_comment("story", "제목", "u", "issue")
        self.assertNotIn(QUESTION, c3)

    def test_notices_single_clean_line(self):
        n = story_mod.notices("story", preset="senior")
        self.assertEqual(len(n), 1)
        self.assertEqual(n[0], story_mod.SENIOR_NOTICE)
        self.assertIn("창작·각색", story_mod.SENIOR_NOTICE)
        self.assertIn("AI", story_mod.SENIOR_NOTICE)
        self.assertEqual(story_mod.ai_notice("story", preset="senior"), story_mod.SENIOR_NOTICE)
        # 기존 story(issue) 고지 2줄은 그대로
        n2 = story_mod.notices("story", preset="issue")
        self.assertEqual(len(n2), 2)
        self.assertEqual(story_mod.ai_notice("story", preset="issue"), "")

    def test_senior_meta_texts(self):
        self.assertIn("3~4단어", story_mod.thumbnail_hint("story", preset="senior"))
        self.assertIn("감정", story_mod.thumbnail_hint("story", preset="senior"))
        self.assertIn("#인생사연", story_mod.hashtags("story", "senior"))
        self.assertEqual(story_mod.playlist("story", "senior"), "인생사연 라디오")
        self.assertIn(QUESTION, story_mod.meta_extra("story", "senior"))


# ================================================================ ④ script.py 배선 (프롬프트 · 자동 교정 · 품질 점검)
class ScriptWiringTest(unittest.TestCase):
    def test_plan_prompt_has_senior_rules_and_beats(self):
        p = script_mod._plan_prompt("자료", "퇴직금 사연", 15, 75, "", "", "story", "senior")
        self.assertIn("0초 인사 금지", p)
        self.assertIn("4분", p)
        self.assertIn("8분", p)
        self.assertIn("12분", p)
        self.assertIn(QUESTION, p)
        # 5분 story(issue)에는 중장편 비트가 없다
        p5 = script_mod._plan_prompt("자료", "이슈", 5, 25, "", "", "story", "issue")
        self.assertNotIn("15~20분 리텐션", p5)

    def test_enforce_opening_fixes_and_logs(self):
        logs = []
        scenes = [{"text": "안녕하세요. 오늘은 사연을 시작합니다. 퇴직금 2억이 사라졌습니다."},
                  {"text": "그런데 그날 밤 전화가 울렸습니다."}]
        out = script_mod.enforce_opening(scenes, mode="story", preset="senior", log=logs.append)
        self.assertTrue(out["fixed"])
        self.assertEqual(out["scenes"][0]["text"], "퇴직금 2억이 사라졌습니다.")
        self.assertTrue(any("0초 인사 금지" in x for x in logs))
        # 다른 프리셋은 건드리지 않는다
        out2 = script_mod.enforce_opening(scenes, mode="story", preset="issue")
        self.assertFalse(out2["fixed"])
        self.assertIn("안녕하세요", out2["scenes"][0]["text"])

    def test_story_quality_and_health_warning(self):
        scenes = [{"text": "안녕하세요. 오늘은 사연입니다. 퇴직금 2억이 사라졌습니다."}]
        q = script_mod.story_quality(scenes, 15, mode="story", preset="senior")
        self.assertEqual(set(q.keys()), {"opening", "hook10", "retention", "endingQuestion", "beats"})
        self.assertFalse(q["opening"]["ok"])
        self.assertEqual(q["beats"], [4.0, 8.0, 12.0])
        txt = script_mod.story_quality_text(q)
        self.assertIn("알고리즘 공식", txt)
        self.assertIn("0초 인사 금지 ✗", txt)
        self.assertEqual(script_mod.story_quality([], 5, mode="story", preset="issue"), {})
        h = script_mod.script_health(scenes, 15, 2, check_chars=False, mode="story", preset="senior")
        self.assertFalse(h["opening"]["ok"])
        self.assertTrue(h["warnings"])
        self.assertIn("⚠", script_mod.health_text(h))


# ================================================================ ⑤ 서버 메타 · 설명란 1줄 · CTR 썸네일 · 첫 댓글 자동 등록
class ServerMetaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()
        cls.ch = ch_mod.resolve({"channels": ch_mod.normalize({})}, "senior_radio")

    def _meta(self, preset="senior", minutes=15):
        old = script_mod.Gemini
        script_mod.Gemini = FakeGemini
        FakeGemini.prompts = []
        try:
            scenes = [{"text": "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다."},
                      {"text": "그런데 그날 밤 아내가 쓰러졌습니다."},
                      {"text": "결국 남은 것은 빈 통장뿐이었습니다. " + QUESTION + " 다음 사연에서 이어집니다."}]
            return self.srv._make_meta({"geminiKeys": ["k"]}, {"title": "퇴직금 2억 사연", "scenes": []},
                                       scenes, {}, minutes, mode="story", preset=preset,
                                       channel=self.ch if preset == "senior" else None)
        finally:
            script_mod.Gemini = old

    def test_ctr_thumbnail_formula_applied_to_story(self):
        meta = self._meta()
        self.assertEqual(len(meta["thumbnail_lines"]), 2)
        for t in meta["thumbnail_lines"]:
            self.assertLessEqual(len(t.split()), 5, t)
        for t in meta["thumbnail_alt_lines"]:
            self.assertLessEqual(len(t.split()), 5, t)
        self.assertTrue(meta["ctrThumbnailLines"])
        self.assertEqual(meta["ctrFormula"], "v2.3.74-extraBold-yellow-white-thick-outline-shadow")
        # issue 프리셋(story)에도 CTR 압축이 적용된다
        meta2 = self._meta(preset="issue")
        for t in meta2["thumbnail_lines"]:
            self.assertLessEqual(len(t.split()), 5, t)
        self.assertTrue(meta2["ctrThumbnailLines"])

    def test_senior_question_and_pinned_comment(self):
        meta = self._meta()
        self.assertIn(QUESTION, meta["viewerQuestion"])
        self.assertTrue(meta["pinned_comment"].startswith(QUESTION))
        self.assertEqual(meta["channelName"], "인생사연 라디오")
        self.assertEqual(meta["preset"], "senior")

    def test_description_single_clean_notice_line(self):
        meta = self._meta()
        d = self.srv._description_text(meta, [{"t": 0, "label": "시작"}], {"pages": []}, None, mode="story")
        self.assertEqual(d.count(story_mod.SENIOR_NOTICE), 1)
        self.assertNotIn(story_mod.FICTION_NOTICE, d)
        self.assertNotIn(self.srv.AI_NOTICE, d)
        self.assertNotIn(story_mod.STORY_AI_NOTICE, d)
        # 기존 issue 프리셋은 v2.3.76 동작 그대로(창작 고지 + AI 안내)
        meta2 = self._meta(preset="issue")
        d2 = self.srv._description_text(meta2, [{"t": 0, "label": "시작"}], {"pages": []}, None, mode="story")
        self.assertIn(story_mod.FICTION_NOTICE, d2)

    def test_auto_upload_payload_and_first_comment_for_senior(self):
        td = tempfile.mkdtemp(prefix="hm2377_up_")
        self.addCleanup(shutil.rmtree, td, True)
        video = os.path.join(td, "본편.mp4")
        with open(video, "wb") as f:
            f.write(b"0" * 1024)
        res = {"folder": td, "video": "본편.mp4", "title": "퇴직금 2억 사연",
               "titles": ["퇴직금 2억 사연"], "description": "아버지 이야기입니다.",
               "hashtags": ["#인생사연"], "tags": ["인생사연"], "mode": "story", "preset": "senior",
               "viewerQuestion": QUESTION + " 그 선택을 댓글로 들려주세요."}
        p = auto_mod.upload_payload(res, mode="story")
        self.assertEqual(p["description"].count(story_mod.SENIOR_NOTICE), 1)
        self.assertNotIn(story_mod.FICTION_NOTICE, p["description"])
        self.assertNotIn(auto_mod.AI_NOTICE, p["description"])
        posted = []

        def uploader(path, title, desc, **kw):
            return {"videoId": "VID23770001", "url": "https://youtu.be/VID23770001", "privacy": "unlisted"}

        def commenter(vid, text, token=None, log=None):
            posted.append((vid, text))
            return {"commentId": "C1", "posted": True}

        out = auto_mod.upload_episode(res, action="unlisted", log=lambda *a: None,
                                      uploader=uploader, commenter=commenter, comment=True)
        self.assertEqual(out["status"], "done")
        self.assertEqual(posted[0][0], "VID23770001")
        self.assertIn(QUESTION, posted[0][1])
        self.assertIn(QUESTION, posted[0][1])   # 대본 엔딩 질문을 그대로 첫 댓글로

    def test_server_wiring_source(self):
        src = _read("서버.py")
        for key in ("production_defaults", "enforce_opening", "story_quality_text",
                    "script_mod.story_quality", "_senior_story", "sub_mod.caption_style",
                    "viewerQuestion", "ctrFormula", "shorts_margin_v(1920)",
                    "story_mod.SENIOR_CHANNEL_NAME"):
            self.assertIn(key, src, key)


# ================================================================ ⑥ 시니어 큰 자막 프리셋
class SeniorSubtitlePresetTest(unittest.TestCase):
    def test_caption_style_default_and_senior(self):
        d = sub_mod.caption_style()
        self.assertEqual((d["preset"], d["size"], d["marginV"], d["cueLimit"], d["stroke"]),
                         ("default", 52, 54, 18, 0))
        s = sub_mod.caption_style(preset="senior")
        self.assertEqual(s["preset"], "senior")
        self.assertGreaterEqual(s["size"], 64)
        self.assertGreater(s["size"], d["size"])
        self.assertLess(s["cueLimit"], d["cueLimit"])
        self.assertGreater(s["stroke"], 0)
        # 설정 옵션(subtitlePreset=senior)으로도 켜진다
        self.assertEqual(sub_mod.caption_style(preset="issue", settings={"subtitlePreset": "senior"})["preset"],
                         "senior")
        # 다른 모드·기본은 그대로
        self.assertEqual(sub_mod.caption_style(preset="issue", settings={})["preset"], "default")
        self.assertEqual(sub_mod.normalize_caption_preset("큰 자막"), "senior")
        self.assertEqual(sub_mod.normalize_caption_preset(""), "default")

    def test_senior_cue_png_renders_bigger_with_outline(self):
        td = tempfile.mkdtemp(prefix="hm2377_sub_")
        self.addCleanup(shutil.rmtree, td, True)
        st = sub_mod.caption_style(preset="senior")
        p1 = sub_mod.render_cue_png("퇴직금 2억이 사라졌습니다", os.path.join(td, "d.png"),
                                    size=sub_mod.CAP_SIZE, margin_v=sub_mod.CAP_MARGIN_V)
        p2 = sub_mod.render_cue_png("퇴직금 2억이 사라졌습니다", os.path.join(td, "s.png"),
                                    size=st["size"], margin_v=st["marginV"], stroke=st["stroke"])
        im1 = Image.open(p1).convert("RGBA")
        im2 = Image.open(p2).convert("RGBA")
        self.assertEqual(im2.size, (1920, 1080))
        # 큰 자막이 더 위로 올라오고(아래끝이 1080 - marginV)
        self.assertLess(im2.getbbox()[3], im1.getbbox()[3])
        # 외곽선이 그려져 불투명 픽셀이 더 많다
        a2 = sum(1 for px in im2.getdata() if px[3] > 200)
        a1 = sum(1 for px in im1.getdata() if px[3] > 200)
        self.assertGreater(a2, a1)


# ================================================================ ⑦ [긴급] 유튜브 쇼츠(9:16) 하단 UI 안전 구역
class ShortsUiSafeZoneTest(unittest.TestCase):
    def test_shared_safe_zone_constants(self):
        self.assertLessEqual(ss_safe.SHORTS_SAFE_BOTTOM_RATIO, ss_safe.SHORTS_UI_TOP_RATIO)
        # 하단에서 최소 30~35% 이상 비운다
        self.assertGreaterEqual(1.0 - ss_safe.SHORTS_SAFE_BOTTOM_RATIO, 0.35)
        self.assertEqual(ss_safe.safe_bottom(1920), 1190)
        self.assertTrue(ss_safe.above_ui(1190, 1920))
        self.assertFalse(ss_safe.above_ui(1192, 1920))
        self.assertEqual(ss_safe.safe_margin_v(1920), 746)

    def test_health_frame_subtitle_above_ui(self):
        td = tempfile.mkdtemp(prefix="hm2377_hf_")
        self.addCleanup(shutil.rmtree, td, True)
        z = shorts_mod.vertical_safe_zone(720, 1280)
        self.assertEqual(z["subBottom"], 653)
        self.assertLessEqual(z["subBottom"], int(1280 * 0.62) + 1)
        info = shorts_mod.make_health_frame(
            os.path.join(td, "f.png"), title="15층 엘리베이터 테스트",
            subtitle="와이어가 끊어지며, 순식간에 추락합니다!", badge="알고보면")
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertLessEqual(sy1, z["subBottom"])
        self.assertLessEqual(sy1 * 1.5, ss_safe.safe_bottom(1920) + 1)   # 1080×1920 환산 62% 안
        self.assertGreaterEqual(sy0, max(b[3] for b in info["titleBoxes"]), "제목과 자막 겹침 0")
        im = Image.open(os.path.join(td, "f.png")).convert("RGBA")
        # 하단 38%(y >= 794)에는 자막이 전혀 없다 = 유튜브 Shorts UI 와 절대 안 겹친다
        band = im.crop((0, int(1280 * 0.62) + 2, 720, 1280))
        self.assertEqual(sum(px[3] for px in band.getdata()), 0)

    def test_hook_layers_above_ui_all_kinds(self):
        for kind in ("health", "card", "cutaway"):
            lay = sh.LAYOUTS[kind]
            hb, cb, ab = (sh.make_layer(kind, 0)[1][k] for k in ("hookBox", "ctaBox", "arrowBox"))
            self.assertLessEqual(cb[3], ss_safe.safe_bottom(lay["h"]), kind)
            self.assertLessEqual(ab[3], ss_safe.safe_bottom(lay["h"]), kind)
            self.assertLessEqual(hb[3], cb[1], kind)
        # cutaway 훅은 자막 캡슐 위
        ci = sh.make_layer("cutaway", 0)[1]
        self.assertLessEqual(ci["ctaBox"][3], int(ca.SUB_BOTTOM - 122))

    def test_cutaway_subtitle_capsule_moved_above_ui(self):
        self.assertEqual(ca.SUB_BOTTOM, 1190.0)
        self.assertLessEqual(ca.SUB_BOTTOM, ca.H * 0.62 + 0.5)
        self.assertGreaterEqual(1.0 - ca.SUB_BOTTOM / float(ca.H), 0.35)
        td = tempfile.mkdtemp(prefix="hm2377_ca_")
        self.addCleanup(shutil.rmtree, td, True)
        sc = ca.get_scene("elevator_safety_drop")
        tl = ca.Timeline(ca.nominal_edges(sc), ca.nominal_edges(sc))
        bg = ca.build_bg(sc)
        sc_nosub = dict(sc)
        sc_nosub["beats"] = [dict(b, sub=[], hl=[]) for b in sc["beats"]]
        a = ca.render_frame(sc, bg, 2.8, tl)
        b = ca.render_frame(sc_nosub, bg, 2.8, tl)
        d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 8 else 0)
        bb = d.getbbox()
        self.assertIsNotNone(bb)
        s = ca.CUTAWAY_OUT_H / float(ca.H)
        self.assertLessEqual(bb[3] / s, ca.H * 0.62 + 8.0, "자막 캡슐이 유튜브 쇼츠 UI 안전선 위")
        self.assertGreaterEqual(bb[1] / s, ca.SUB_BOTTOM - 150.0)

    def test_card_end_and_card_frame_text_above_ui(self):
        td = tempfile.mkdtemp(prefix="hm2377_card_")
        self.addCleanup(shutil.rmtree, td, True)
        # 4초 끝카드 — 글씨가 모두 62% 위
        p = os.path.join(td, "card.png")
        shorts_mod.make_card(p, "퇴직금 2억을 나눠주고 후회한 날", line2="본편 전체 보기")
        im = Image.open(p).convert("RGB")
        w, h = im.size
        rows = [y for y in range(h) if any(min(im.getpixel((x, y))) < 200 for x in range(0, w, 6))]
        self.assertTrue(rows)
        self.assertLessEqual(max(rows), ss_safe.safe_bottom(h), "끝카드 글씨가 유튜브 쇼츠 UI 위")
        # 카드형 역사 쇼츠 흰 카드 — 카드·핵심 대사가 모두 62% 위
        info = shorts_mod.make_card_frame(os.path.join(td, "cf.png"), title="퇴직금 2억 사연",
                                          caption="아내가 쓰러진 날 아무도 오지 않았습니다")
        im2 = Image.open(os.path.join(td, "cf.png")).convert("RGBA")
        white_rows = [y for y in range(h) if im2.getpixel((540, y))[3] > 200]
        self.assertTrue(white_rows)
        self.assertLessEqual(max(white_rows), ss_safe.safe_bottom(h))
        self.assertLessEqual(info["media"][1] + info["media"][3], ss_safe.safe_bottom(h))

    def test_stick_shorts_subtitle_margin_above_ui(self):
        self.assertEqual(sub_mod.shorts_margin_v(1920), 746)
        self.assertEqual(sub_mod.shorts_margin_v(1080), 426)
        # 9:16 자막 PNG: 자막 박스 아랫선이 62% 안에 온다
        td = tempfile.mkdtemp(prefix="hm2377_vsub_")
        self.addCleanup(shutil.rmtree, td, True)
        p = os.path.join(td, "v.png")
        sub_mod.render_cue_png("와이어가 끊어지며, 순식간에 추락합니다!", p, w=1080, h=1920,
                               size=50, margin_v=sub_mod.shorts_margin_v(1920))
        im = Image.open(p).convert("RGBA")
        self.assertLessEqual(im.getbbox()[3], ss_safe.safe_bottom(1920), "세로 쇼츠 자막이 UI 안전선 위")
        self.assertGreaterEqual(1.0 - im.getbbox()[3] / 1920.0, 0.35)


# ================================================================ 〓 [원칙] 본편 앞부분 그대로 쇼츠 추출 (성재님 11:06)
class MainExtractShortsTest(unittest.TestCase):
    def test_opening_45s_preferred_over_later_peak(self):
        scenes = ([{"text": "조용한 아침이었습니다."}] + [{"text": "평범한 하루였습니다."}]
                  * 9 + [{"text": "그런데 그 순간, 아무도 몰랐던 반전이 시작됐습니다. 왜? 정말?"}]
                  * 6)
        plan = [{"duration": 10.0} for _ in range(16)]          # 0~160초
        start, dur = shorts_mod.pick_window(plan, scenes, total=160)
        self.assertLessEqual(start, shorts_mod.OPENING_PICK_SEC)
        self.assertLess(start, 70.0)                            # 뒤쪽에 더 센 반전이 있어도 앞부분에서 뽑는다
        self.assertGreaterEqual(dur, shorts_mod.SHORTS_MIN_BODY)
        self.assertLessEqual(dur + shorts_mod.CARD_SEC, shorts_mod.SHORTS_MAX + 0.01)

    def test_sentence_boundary_cut(self):
        text = ("첫 문장은 여기서 끝이 납니다. 두 번째 문장은 조금 더 길게 이어집니다. "
                "세 번째 문장도 이어집니다.")
        plan = [{"duration": 15.0} for _ in range(4)]
        scenes = [{"text": text} for _ in plan]
        start, dur = shorts_mod.pick_window(plan, scenes, total=60, target=32.0, card_sec=4.0, xfade=0.8)
        ends = shorts_mod.sentence_ends(plan, scenes, xfade=0.8)
        self.assertTrue(any(abs(e - (start + dur)) <= 0.06 for e in ends), (start, dur, ends))
        self.assertLessEqual(dur + 4.0, shorts_mod.SHORTS_MAX)
        d2 = shorts_mod.snap_sentence_end(plan, scenes, 0.0, 28.0, xfade=0.8)
        self.assertLessEqual(d2, 28.0)                           # 늘리지 않는다
        self.assertTrue(any(abs(e - d2) <= 0.06 for e in ends))

    def test_snap_safe_without_text(self):
        self.assertEqual(shorts_mod.snap_sentence_end([{"duration": 10.0}] * 5, None, 0.0, 28.0), 28.0)
        self.assertEqual(shorts_mod.snap_sentence_end([], [], 0, 0), 0)
        # 짧은 쇼츠(전체가 목표보다 짧음)는 그대로 전부 쓴다
        self.assertEqual(shorts_mod.pick_window([{"duration": 10.0}] * 2, None, total=20),
                         (0.0, 20.0))

    def test_server_wires_main_extraction_and_hook_for_all_shorts(self):
        src = _read("서버.py")
        self.assertIn("shorts_mod.pick_window(scene_plan, scenes, dur", src)
        self.assertIn("hk_on = bool(shorts_hook_mod.enabled(s))", src)   # 건강 외 쇼츠에도 끝 훅
        self.assertIn("card_hook_seq=hk_card", src)
        self.assertIn("def snap_sentence_end(", _read(os.path.join("engine", "shorts.py")))



# ================================================================ ⑧ 쇼츠 기본 = 본편 앞부분 + 2D 졸라맨 + 96BPM + 안전 자막 + 끝 훅 (성재님 11:06 · 11:08)
class StickmanShortsDefaultTest(unittest.TestCase):
    def test_default_visual_is_stickman(self):
        from engine import stickman as st
        from engine import music
        self.assertEqual(st.SHORTS_VISUAL_DEFAULT, "stickman")
        self.assertEqual(st.shorts_visual_default({}), "stickman")
        self.assertEqual(st.shorts_visual_default({"shortsVisual": "crop"}), "crop")   # 기존 옵션 유지
        self.assertEqual(st.shorts_visual_default({"shortsVisual": "card"}), "card")
        self.assertEqual(st.SHORTS_BGM_BPM, 96)
        self.assertEqual(music.SHORTS_BPM, 96.0)
        self.assertIn("shorts", music.CALM_SHORTS_STYLES)

    def test_stickman_frame_above_subtitle_and_ui(self):
        from engine import stickman as st
        td = tempfile.mkdtemp(prefix="hm2377_stk_")
        self.addCleanup(shutil.rmtree, td, True)
        p = os.path.join(td, "f.png")
        st.render_shorts_frame("그런데 그날 밤 2억이 사라졌습니다. 아무도 몰랐습니다.",
                               p, title="퇴직금 2억이 사라진 날", index=0)
        im = Image.open(p).convert("RGB")
        self.assertEqual(im.size, (1080, 1920))
        bg = (255, 252, 244)
        rows = [y for y in range(1920)
                if any(sum(abs(a - b) for a, b in zip(im.getpixel((x, y)), bg)) > 12
                       for x in range(0, 1080, 8))]
        self.assertTrue(rows)
        self.assertLessEqual(max(rows), int(1920 * 0.545) + 2)        # 카드·졸라맨은 위 54.5% 안
        self.assertLessEqual(max(rows), ss_safe.safe_bottom(1920) - 140)   # 자막(≈1068~1188) 겹침 0
        band = im.crop((0, ss_safe.safe_bottom(1920), 1080, 1920))    # 하단 38% = 유튜브 쇼츠 UI 자리
        self.assertTrue(all(px == bg for px in band.getdata()))

    def test_calm_96bpm_shorts_bgm(self):
        import wave
        import numpy as np
        from engine import music
        td = tempfile.mkdtemp(prefix="hm2377_bgm_")
        self.addCleanup(shutil.rmtree, td, True)
        p = os.path.join(td, "b.wav")
        music.make_bgm(p, 3.0, style="shorts")
        w = wave.open(p, "rb")
        self.assertEqual(w.getnchannels(), 2)
        self.assertAlmostEqual(w.getnframes() / float(w.getframerate()), 3.0, delta=0.05)
        d = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        self.assertGreater(int(np.abs(d).max()), 1000)                 # 소리 있음
        self.assertLess(abs(float(d.mean())), 200)                     # DC 없음

    def test_server_uses_main_extract_stickman_default(self):
        src = _read("서버.py")
        for key in ("def _stickman_shorts_from_main(", "stick_mod.shorts_visual_default(s)",
                    "stick_mod.render_shorts_frame(", 'style=\"shorts\")',
                    "shorts_mod.pick_window(scene_plan, scenes, total",
                    "shorts_hook_mod.make_layer_file("):
            self.assertIn(key, src, key)
        self.assertIn("video_mod.make_card_shorts(video_path, sp", src)   # 기존 옵션 경로 유지
        sk = _read(os.path.join("engine", "stickman.py"))
        for key in ("def render_shorts_frame(", "def shorts_visual_default(", "SHORTS_BGM_BPM = 96"):
            self.assertIn(key, sk, key)


if __name__ == "__main__":
    unittest.main()
