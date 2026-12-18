# -*- coding: utf-8 -*-
"""v2.3.22 — 대사형 스토리텔링 대본 개편.

성재님 2026-12-18 — 유튜브에 올라간 백제 편을 보고
  "스토리대본이 너무 재미없어. 대사같이 만들어야지"
  "히스토리는 영상은 수익화때문에 만드는거야. 구독자들이 보고 지루하지않고 의미가있어야해."

· 교과서·백과사전·다큐 해설문투를 금지하고, 첫 15초를 대사로 열며, 장면 둘 중 하나에는
  큰따옴표 대사·독백이 들리게 한다 (TALK_RULES).
· 설계도에 장면별 '말하는 사람'(voices)을 넣어, 대사가 실제로 그 인물의 입에서 나오게 한다.
· 대사가 없는 장면은 제한된 횟수(기본 10장면) 안에서 '대사가 들리는 장면'으로 다시 쓴다.
· 재미만 남지 않도록 **맥락·통찰·의미**(왜 그랬나 · 무엇이 바뀌었나 · 무엇이 남았나)를 함께 요구한다.
· AI 상투어("흥미롭게도"·"역사의 아이러니"·"결론적으로"·"오늘날 우리가 기억해야")를 금지하고
  검수보고에 대사 줄 수·비중·AI 상투어 개수를 숫자로 남긴다.

    python -m unittest tests.test_v2322 -v
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import script as script_mod      # noqa: E402
from engine import version as version_mod    # noqa: E402


# ------------------------------------------------------------------ 대역
class Quiet:
    """프롬프트만 모으는 대역 — 대사가 없는 나레이션으로 답한다."""

    def __init__(self):
        self.prompts = []

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        n = 2
        if "[이번에 쓸 장면]" in prompt:
            body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
            n = len(re.findall(r"^\s*\d+\.\s", body, re.M)) or 2
        out = []
        for i in range(min(6, max(1, n))):
            out.append("[장면: 장면 %d | scene %d]\n성문은 조용했습니다. 안쪽에서 등불 하나가 꺼졌죠. "
                       "바람이 차가웠습니다. 아무도 말하지 않았습니다." % (i + 1, i + 1))
        return "\n\n".join(out)


def plan_of(n, category="korea_history", voices=True):
    scenes = []
    for i in range(n):
        s = {"no": i + 1, "heading": "장면 %d" % (i + 1), "keyword_ko": "인경궁",
             "keyword_en": "In경gung palace", "imagePromptEn": "a palace hall", "shot": "wide"}
        if voices:
            s["voices"] = ["광해군", "신하"]
        scenes.append(s)
    return {"title": "인경궁 — 광해군이 세우고 인조가 헐어버린 비운의 궁궐", "hook": "왜 허물었을까",
            "category": category, "scenes": scenes}


NO_DIALOGUE = "그날 밤 궁궐은 조용했습니다. 등불 하나가 바람에 흔들렸습니다. 아무도 잠들지 못했습니다."
WITH_DIALOGUE = "신하가 고개를 숙였습니다. \"전하, 성문이 열렸습니다.\" 등불이 흔들렸습니다. 밤은 길었습니다."


# ------------------------------------------------------------------ 1. 규칙
class TalkRulesTest(unittest.TestCase):
    def test_rules_block_exists_and_is_used_by_doc_mode(self):
        t = script_mod.TALK_RULES
        self.assertIn("대사형 스토리텔링", t)
        self.assertIn("첫 15초", t)
        self.assertIn('"…"', t)                      # 큰따옴표 대사
        self.assertIn("두 장면 연속", t)              # 대사 없는 장면을 연속 두지 않는다
        # v2.3.28 — 다큐/인포그래픽은 대사 주고받기 금지 · 1인 내레이터 설명체로 전환 (TALK_RULES 대신 NARRATOR_RULES)
        self.assertIn(script_mod.NARRATOR_RULES, script_mod.doc_block("history"))
        self.assertNotIn(script_mod.TALK_RULES, script_mod.doc_block("history"))
        self.assertEqual(script_mod.doc_block("story"), "")
        self.assertEqual(script_mod.doc_block("stickman"), "")
        self.assertEqual(script_mod.talk_block("story"), "")
        self.assertEqual(script_mod.talk_block("history"), script_mod.NARRATOR_RULES)
        self.assertIn("대사 주고받기 금지", script_mod.NARRATOR_RULES)
        self.assertIn("한 명의 다큐 내레이터", script_mod.NARRATOR_RULES)

    def test_rules_ban_textbook_and_ai_cliches(self):
        t = script_mod.TALK_RULES
        for word in ("교과서", "백과사전", "~라는 기록이 남아 있습니다",
                     "흥미롭게도", "역사의 아이러니", "결론적으로", "오늘날 우리가 기억해야"):
            self.assertIn(word, t, word)

    def test_rules_keep_dramatic_rhythm(self):
        t = script_mod.TALK_RULES
        self.assertIn("긴장", t)
        self.assertIn("반전", t)
        self.assertIn("여운", t)

    def test_rules_demand_meaning_for_monetization(self):
        """성재님 기준 — \"지루하지않고 의미가있어야해\". 자극만 남는 대본이 되면 안 된다."""
        t = script_mod.TALK_RULES
        self.assertIn("수익", t)
        self.assertIn("맥락", t)
        self.assertIn("통찰", t)
        self.assertIn("왜 그랬나", t)
        self.assertIn("기록을 바꾸지 않는다", t)
        self.assertIn("선정적", t)                    # 자극만을 위한 묘사 금지
        self.assertIn("질문 하나", t)                 # 에필로그는 감상 유도가 아니라 질문

    def test_ai_tell_list_has_the_four_banned_phrases(self):
        for word in ("흥미롭게도", "역사의 아이러니", "결론적으로", "오늘날 우리가 기억해야"):
            self.assertIn(word, script_mod.AI_TELL, word)

    def test_style_points_at_dialogue_and_keeps_old_promises(self):
        s = script_mod.STYLE
        self.assertIn("대사형 스토리텔링", s)
        self.assertIn("큰따옴표", s)
        self.assertNotIn("긴 인용 대신", s)           # 인용을 줄이던 옛 지시는 없앴다
        for word in ("달빛 역사관", "~였죠", "25자", "감각", "따라서", "여러분",
                     "문장을 중간에서 자르지 않는다", "형태만 참고", "침실"):
            self.assertIn(word, s, word)


# ------------------------------------------------------------------ 2. 설계도 — 말하는 사람
class PlanVoiceTest(unittest.TestCase):
    def test_plan_prompt_asks_voices_per_scene(self):
        g = Quiet()
        reply = json.dumps({"title": "인경궁", "hook": "왜 허물었을까",
                            "scenes": [{"heading": "1623년 서궐", "voices": ["광해군"],
                                        "keyword_ko": "인경궁", "keyword_en": "palace",
                                        "imagePromptEn": "a hall"} for _ in range(3)]},
                           ensure_ascii=False)
        g.generate = lambda prompt, **kw: (g.prompts.append(prompt) or reply)
        script_mod.plan_scenes(g, "자료", "인경궁", 5, 3, log=lambda *_: None)
        p = g.prompts[0]
        # v2.3.28 — voices/말하는 사람 대신 1인 내레이터 규칙
        self.assertIn("1인 내레이터", p)
        self.assertIn(script_mod.NARRATOR_RULES, p)
        self.assertIn("연도·정의 나열 금지", p)        # 기존 훅 규칙 유지
        self.assertIn("통찰", p)                       # 의미 규칙도 설계도에 들어간다
        self.assertNotIn("절반 이상의 장면", p)

    def test_scene_line_shows_who_speaks(self):
        g = Quiet()
        script_mod.write_scenes(g, plan_of(3), "자료", 5, 60, log=lambda *_: None)
        first = g.prompts[0]
        self.assertIn("말하는 사람: 광해군, 신하", first)

    def test_scene_line_survives_missing_or_string_voices(self):
        g = Quiet()
        plan = plan_of(2)
        plan["scenes"][0].pop("voices")
        plan["scenes"][1]["voices"] = "인조"
        script_mod.write_scenes(g, plan, "자료", 5, 60, log=lambda *_: None)
        first = g.prompts[0]
        self.assertIn("말하는 사람: 인조", first)


# ------------------------------------------------------------------ 3. 집필 프롬프트
class WritePromptTest(unittest.TestCase):
    def test_chunk_prompt_carries_narrator_rules(self):
        g = Quiet()
        script_mod.write_scenes(g, plan_of(3), "자료", 5, 60, log=lambda *_: None)
        p = g.prompts[0]
        # v2.3.28 — 대사 주고받기 없이 1인 내레이터 설명체
        self.assertIn("[1인 내레이터 설명체 — v2.3.28", p)
        self.assertIn("대사 주고받기 금지", p)
        self.assertIn(script_mod.NARRATOR_RULES, p)
        self.assertNotIn(script_mod.TALK_RULES, p)
        self.assertIn("흥미롭게도", p)                 # 금지어가 지시문에 있다

    def test_story_mode_does_not_get_dialogue_rules(self):
        g = Quiet()
        script_mod.write_scenes(g, plan_of(2), "자료", 5, 60, log=lambda *_: None,
                                mode="story", preset="case")
        p = g.prompts[0]
        self.assertNotIn(script_mod.TALK_RULES, p)
        self.assertNotIn("[대사 — v2.3.22", p)

    def test_repair_prompt_keeps_narrator_rules(self):
        p = script_mod._repair_prompt({"no": 2, "heading": "장면", "keyword_ko": "인경궁",
                                       "keyword_en": "palace"}, "앞", "자료", 60, "history", "")
        self.assertIn(script_mod.NARRATOR_RULES, p)
        self.assertIn("대사 주고받기 금지", p)

    def test_shorten_prompt_keeps_dialogue_lines(self):
        p = script_mod.shorten_prompt([{"no": 1, "heading": "장면", "text": WITH_DIALOGUE}],
                                      "", "자료", 60, mode="history")
        self.assertIn("대사는 살린다", p)


# ------------------------------------------------------------------ 4. 대사 세기
class DialogueStatsTest(unittest.TestCase):
    def test_counts_straight_and_curly_quotes(self):
        self.assertTrue(script_mod.has_dialogue('그가 말했습니다. "살려 주십시오."'))
        self.assertTrue(script_mod.has_dialogue("그가 말했습니다. “살려 주십시오.”"))
        self.assertTrue(script_mod.has_dialogue("『실록』에는 「물러가라」고 적혔습니다."))
        self.assertFalse(script_mod.has_dialogue(NO_DIALOGUE))
        self.assertEqual(len(script_mod.dialogue_lines(WITH_DIALOGUE)), 1)

    def test_stats_give_scene_counts_and_ratio(self):
        st = script_mod.dialogue_stats([{"text": WITH_DIALOGUE}, {"text": NO_DIALOGUE}])
        self.assertEqual(st["scenes"], 2)
        self.assertEqual(st["scenesWithDialogue"], 1)
        self.assertEqual(st["lines"], 1)
        self.assertGreater(st["ratio"], 0.0)
        self.assertLess(st["ratio"], 0.6)

    def test_report_shows_dialogue_and_ai_tell(self):
        rep = script_mod.narration_report([
            {"text": "“성을 버려라.” 그 말을 한 이는 임금이었습니다. 흥미롭게도 아무도 묻지 않았습니다."},
            {"text": NO_DIALOGUE}])
        self.assertEqual(rep["dialogueLines"], 1)
        self.assertEqual(rep["dialogueScenes"], 1)
        self.assertEqual(rep["aiTell"], 1)
        txt = script_mod.report_text(rep)
        self.assertIn("대사 1줄(1/2장면", txt)
        self.assertIn("AI 상투어 1개", txt)

    def test_report_still_shows_old_numbers(self):
        rep = script_mod.narration_report([{"text": NO_DIALOGUE}])
        txt = script_mod.report_text(rep)
        for word in ("문장", "상투어", "감각 묘사"):
            self.assertIn(word, txt)


# ------------------------------------------------------------------ 5. 어느 장면에 대사를 넣을까
class DialoguePicksTest(unittest.TestCase):
    def test_first_scene_always_gets_a_line(self):
        picks = script_mod._dialogue_picks(set(), 8)
        self.assertIn(0, picks)

    def test_no_two_silent_scenes_in_a_row_after_picks(self):
        n = 20
        picks = set(script_mod._dialogue_picks(set(), n))
        filled = picks | {n - 1}                       # 마지막 장면은 손대지 않는다
        self.assertFalse([i for i in range(1, n) if i not in filled and i - 1 not in filled],
                         "대사 없는 장면이 두 장면 연속 남았습니다")

    def test_limit_caps_rewrites(self):
        picks = script_mod._dialogue_picks(set(), 40, limit=10)
        self.assertLessEqual(len(picks), 10)
        self.assertIn(0, picks)

    def test_enough_dialogue_means_no_picks(self):
        self.assertEqual(script_mod._dialogue_picks(set(range(8)), 8), [])

    def test_last_scene_is_skipped(self):
        picks = script_mod._dialogue_picks({0, 1, 2}, 6, skip=(5,))
        self.assertNotIn(5, picks)


# ------------------------------------------------------------------ 6. 대사 보강
class FakeRewrite:
    """대사 보강 요청에만 정해진 답을 주고, 묶음 요청에는 대사 없는 나레이션을 준다."""

    def __init__(self, reply=None, raise_exc=None):
        self.prompts = []
        self.reply = reply
        self.raise_exc = raise_exc

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        if script_mod.DIALOGUE_MARK not in prompt:
            return "[장면: 장면 | scene]\n%s" % NO_DIALOGUE
        if self.raise_exc:
            raise self.raise_exc
        return "[장면: 인경궁 | palace]\n%s" % (self.reply or WITH_DIALOGUE)


def scenes_of(n, text=NO_DIALOGUE):
    out = []
    for i in range(n):
        out.append({"no": i + 1, "heading": "장면 %d" % (i + 1), "keyword_ko": "인경궁",
                    "keyword_en": "palace", "text": text})
    return out


class EnsureDialogueTest(unittest.TestCase):
    def setUp(self):
        self.logs = []

    def run_ensure(self, g, scenes, plan=None, **kw):
        return script_mod.ensure_dialogue(g, plan or plan_of(len(scenes)), scenes, "자료", 60,
                                          log=self.logs.append, **kw)

    def test_rewrites_silent_scenes_into_dialogue(self):
        g = FakeRewrite()
        got = self.run_ensure(g, scenes_of(6))
        self.assertGreaterEqual(script_mod.dialogue_stats(got)["scenesWithDialogue"], 3)
        self.assertTrue(script_mod.has_dialogue(got[0]["text"]))       # 첫 15초는 대사로
        self.assertTrue(any("대사를 넣었습니다" in m for m in self.logs))
        self.assertTrue(any("대사 점검:" in m for m in self.logs))

    def test_rewrites_only_scenes_that_need_it(self):
        g = FakeRewrite()
        scenes = scenes_of(6)
        scenes[0]["text"] = WITH_DIALOGUE
        scenes[1]["text"] = WITH_DIALOGUE
        scenes[2]["text"] = WITH_DIALOGUE
        scenes[3]["text"] = WITH_DIALOGUE
        got = self.run_ensure(g, scenes)
        self.assertLessEqual(len(g.prompts), 2)
        self.assertEqual(got[0]["text"], WITH_DIALOGUE)                # 이미 대사가 있으면 그대로

    def test_no_calls_when_every_scene_speaks(self):
        g = FakeRewrite()
        got = self.run_ensure(g, scenes_of(4, WITH_DIALOGUE))
        self.assertEqual(g.prompts, [])
        self.assertEqual(len(got), 4)

    def test_last_epilogue_scene_is_left_alone(self):
        g = FakeRewrite()
        scenes = scenes_of(6)
        got = self.run_ensure(g, scenes)
        self.assertEqual(got[-1]["text"], NO_DIALOGUE)

    def test_reply_without_dialogue_is_rejected(self):
        g = FakeRewrite(reply=NO_DIALOGUE)
        got = self.run_ensure(g, scenes_of(4))
        self.assertEqual([s["text"] for s in got], [NO_DIALOGUE] * 4)

    def test_cut_sentence_reply_is_rejected(self):
        g = FakeRewrite(reply="신하가 말했습니다. \"성문이 열렸\"")
        got = self.run_ensure(g, scenes_of(4))
        self.assertEqual([s["text"] for s in got], [NO_DIALOGUE] * 4)

    def test_too_long_or_too_short_reply_is_rejected(self):
        for bad in ("\"열려라.\"", "\"열려라.\" " + "그리고 " * 80 + "끝."):
            g = FakeRewrite(reply=bad)
            got = self.run_ensure(g, scenes_of(4))
            self.assertEqual([s["text"] for s in got], [NO_DIALOGUE] * 4, bad[:20])

    def test_failure_is_skipped_not_fatal(self):
        g = FakeRewrite(raise_exc=RuntimeError("boom"))
        got = self.run_ensure(g, scenes_of(4))
        self.assertEqual(len(got), 4)
        self.assertTrue(any("건너뜁니다" in m for m in self.logs))

    def test_stickman_and_story_modes_are_untouched(self):
        for mode in ("story", "stickman"):
            g = FakeRewrite()
            got = self.run_ensure(g, scenes_of(4), mode=mode)
            self.assertEqual(g.prompts, [], mode)
            self.assertEqual(len(got), 4)

    def test_keeps_other_scene_fields(self):
        g = FakeRewrite()
        scenes = scenes_of(4)
        scenes[0]["camera"] = "zoom_in"
        got = self.run_ensure(g, scenes)
        self.assertEqual(got[0]["camera"], "zoom_in")
        self.assertEqual(got[0]["no"], 1)
        self.assertEqual(got[0]["heading"], "장면 1")

    def test_prompt_keeps_source_and_case_rules(self):
        g = FakeRewrite()
        self.run_ensure(g, scenes_of(2), plan=plan_of(2, category="korea_case"),
                        extra_rules="[참고 자료 재창작 규칙] 원문을 배끼지 않는다")
        p = g.prompts[-1]
        self.assertIn(script_mod.DIALOGUE_MARK, p)
        self.assertIn("참고 자료 재창작 규칙", p)
        self.assertIn("노란딱지", p)
        self.assertIn("말하는 사람: 광해군, 신하", p)
        self.assertIn("통찰", script_mod.TALK_RULES)

    def test_stop_request_is_honoured(self):
        g = FakeRewrite()
        with self.assertRaises(InterruptedError):
            self.run_ensure(g, scenes_of(4), should_stop=lambda: True)


# ------------------------------------------------------------------ 7. write_scenes 전체
class WriteScenesDialogueTest(unittest.TestCase):
    def test_full_pipeline_uses_single_narrator_without_dialogue(self):
        g = FakeRewrite()
        logs = []
        got = script_mod.write_scenes(g, plan_of(6), "자료", 5, 60, log=logs.append)
        self.assertEqual(len(got), 6)
        st = script_mod.dialogue_stats(got)
        self.assertEqual(st["scenesWithDialogue"], 0)     # v2.3.28 — 대사 주고받기 없음
        self.assertFalse(any(script_mod.DIALOGUE_MARK in p for p in g.prompts))
        self.assertTrue(any("1인 내레이터 설명체" in p for p in g.prompts))
        self.assertFalse(any("대사 점검:" in m for m in logs))

    def test_progress_callback_still_runs(self):
        seen = []
        script_mod.write_scenes(Quiet(), plan_of(6), "자료", 5, 60, log=lambda *_: None,
                                progress=lambda p, m: seen.append((p, m)))
        self.assertTrue(seen)
        self.assertEqual(seen[-1][0], 100)


# ------------------------------------------------------------------ 8. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2322(self):
        # v2.3.23 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.22 기능이 남아 있는지 본다)
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 22))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_this_version(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("대사", readme)


if __name__ == "__main__":
    unittest.main(verbosity=2)
