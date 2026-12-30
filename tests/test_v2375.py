# -*- coding: utf-8 -*-
"""v2.3.75 — 🏗 AI 설명 그림 건축 고정 프롬프트 제거 + 핵심 피사체 앵커 (0원).

    python -m unittest tests.test_v2375 -v

성재님 2026-12-29 — 승용차 편 `202612291737_1b0376`(「평범한 승용차는 왜 스포츠카처럼 낮고 넓게
안 만들까?」)의 AI 설명 그림 18컷과 썸네일이 전부 흰 건물로 나와 자체 검수가 업로드를 차단했다:
  자체 검수 — 썸네일 및 대표 장면에 자동차 대신 건물(건축물) 이미지가 메인으로 잘못 사용됨

원인
· AI 설명 그림 스타일 접두어·꼬리에 architectural / architecture explainer video /
  architectural and engineering cutaway 가 모든 주제에 하드코딩
· 앵글 문구의 structure · ground and the interior · site plan + 핵심 피사체(승용차·차체·스포츠카…) 사전 부재
  → VIDEO SUBJECT 앵커가 'a road' 뿐 · 가림막 전용 바람 묘사(fence surface)가 다른 주제에 누출
· 유료 Nano Banana 3 18장 모두 실패(retriedFree 18 · paidGenerated 0)했는데 실패 사유가 로그에 없었음

검증 핵심
· is_architecture_topic 분기 — 비건축(승용차·세탁기·가림막)은 건축 낱말 0 + 핵심 피사체 앵커 + NO BUILDING 금지,
  건축(아파트 엘리베이터·초고층 빌딩) 주제는 기존 건축 문구 그대로.
· 유료/무료 폴백(같은 _new_prompt) 프롬프트 모두 같은 주제 맞춤 프롬프트 · 유료 실패 사유 기록(paidErrors · 로그).
· 버전 2.3.75 · zip sha256 · README · 이전 기능 그대로.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image                     # noqa: E402

from engine import curiosity as cu        # noqa: E402
from engine import health as hm           # noqa: E402
from engine import version as version_mod  # noqa: E402

CAR_TITLE = "평범한 승용차는 왜 스포츠카처럼 낮고 넓게 안 만들까?"
WASH_TITLE = "세탁기 탈수 시 왜 드럼이 흔들릴까?"
ELEV_TITLE = "아파트 엘리베이터는 왜 줄이 끊어져도 안 떨어질까?"
BLDG_TITLE = "초고층 빌딩은 태풍에 왜 안 무너질까?"
FENCE_TITLE = "높이 3m 공사장 철판 가림막, 태풍이 불면 왜 종이처럼 안 쓰러질까?"

BANNED_POSITIVE = ("building", "apartment", "architect", "architectural", "skyscraper",
                   "architectural model", "건축", "건물", "단면도 모형")
NO_BUILDING_MARKS = ("NO BUILDING", "no building", "no apartment", "no house",
                     "architectural model", "no skyscraper")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _positive(prompt):
    """프롬프트의 긍정 묘사 부분(금지 문구 NO BUILDING 앞까지)."""
    return str(prompt or "").split("NO BUILDING", 1)[0]


def _pattern(path, seed=1, w=640, h=360):
    """시드마다 판이 크게 다른 무늬 그림(지각 해시가 서로 다르다)."""
    import numpy as np
    rng = np.random.RandomState(int(seed) % 100000 + 1)
    arr = rng.randint(0, 256, (24, 40, 3)).astype("uint8")
    im = Image.fromarray(arr).resize((w, h), Image.NEAREST)
    im.save(path, "PNG")
    return path


# ================================================================ ① 버전 · 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2375_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 75))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertIn(cur, str(v.get("zipFallback") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("건축", "승용차", "architectural", "NO BUILDING", "is_architecture_topic",
                     "AI_BUILDING_NEGATIVE", "paidErrors"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("v2.3.75 (2026-12-29)", readme)
        self.assertIn("## v2.3.75 자세히", readme)
        self.assertIn("## v2.3.74 자세히", readme)
        # v2.3.77 상단 v2.3.77 절 추가로 30000 → 38000 (v2.3.76 절 이후)
        self.assertIn("2.3.24", readme[:38000])

    def test_contract_lines(self):
        c = _read(os.path.join("engine", "curiosity.py"))
        for line in ("def is_architecture_topic(", "AI_EXPLAIN_STYLE_PREFIX_PLAIN",
                     "AI_EXPLAIN_STYLE_PREFIX_ARCH", "AI_EXPLAIN_STYLE_TAIL_PLAIN",
                     "AI_EXPLAIN_STYLE_TAIL_ARCH", "AI_BUILDING_NEGATIVE",
                     "def arch_terms_in(", "def ai_shot_en_for(", "NO BUILDING",
                     "def is_fence_topic(", "AI_SHOT_ANGLES", "def ai_shot_for_order(",
                     "def ai_prompt_for_cut(", "def ai_negative_for("):
            self.assertIn(line, c, line)
        h = _read(os.path.join("engine", "health.py"))
        for line in ("paidErrors", "유료 실패%s → 0원 무료 재시도 성공", "_new_prompt(",
                     "retriedFree"):
            self.assertIn(line, h, line)

    def test_release_zip_exists_matches_sha256(self):
        v = json.loads(_read("version.json"))
        cur = version_mod.VERSION
        zp = os.path.join(ROOT, "history-maker-%s.zip" % cur)
        self.assertTrue(os.path.isfile(zp), os.path.basename(zp) + " 이 저장소 루트에 없습니다")
        h = hashlib.sha256()
        with open(zp, "rb") as f:
            for chunk in iter(lambda: f.read(262144), b""):
                h.update(chunk)
        self.assertEqual(h.hexdigest(), v["sha256"])
        self.assertEqual(os.path.getsize(zp), int(v["size"]))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
            self.assertIn("히스토리메이커/engine/curiosity.py", names)
            self.assertIn("히스토리메이커/tests/test_v2375.py", names)
            ver = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % cur, ver)
            cur_src = z.read("히스토리메이커/engine/curiosity.py").decode("utf-8")
            self.assertIn("def is_architecture_topic(", cur_src)
            self.assertIn("AI_EXPLAIN_STYLE_PREFIX_PLAIN", cur_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % cur, " ".join(names))


# ================================================================ ② 건축 주제 분기
class ArchitectureBranchTest(unittest.TestCase):
    def test_is_architecture_topic(self):
        self.assertFalse(cu.is_architecture_topic(CAR_TITLE))
        self.assertFalse(cu.is_architecture_topic(WASH_TITLE))
        self.assertFalse(cu.is_architecture_topic(FENCE_TITLE))
        self.assertTrue(cu.is_architecture_topic(ELEV_TITLE))
        self.assertTrue(cu.is_architecture_topic(BLDG_TITLE))
        self.assertTrue(cu.is_architecture_topic("다리는 왜 무너지지 않을까?"))
        self.assertTrue(cu.is_architecture_topic("집이 왜 무너지지 않는지"))
        # '기다리는' 같은 낱말 안의 '다리' 는 다리가 아니다
        self.assertFalse(cu.is_architecture_topic("버스를 왜 오래 기다리는 걸까?"))

    def test_style_constants_have_no_architecture_by_default(self):
        self.assertNotIn("architect", cu.AI_EXPLAIN_STYLE_PREFIX.lower())
        self.assertNotIn("architect", cu.AI_EXPLAIN_STYLE_TAIL.lower())
        self.assertNotIn("isometric", cu.AI_EXPLAIN_STYLE_PREFIX.lower())
        self.assertIn("explainer", cu.AI_EXPLAIN_STYLE_PREFIX.lower())
        self.assertIn("architecture", cu.AI_EXPLAIN_STYLE_PREFIX_ARCH.lower())
        self.assertIn("architectural", cu.AI_EXPLAIN_STYLE_TAIL_ARCH.lower())
        self.assertNotIn("architect", cu.AI_EXPLAIN_STYLE_PREFIX_PLAIN.lower())
        self.assertNotIn("architect", cu.AI_EXPLAIN_STYLE_TAIL_PLAIN.lower())
        # 기존 계약: 접두어·꼬리 상수는 두 갈래 모두에 공통 부분으로 들어간다
        self.assertTrue(cu.AI_EXPLAIN_STYLE_PREFIX_ARCH.startswith(cu.AI_EXPLAIN_STYLE_PREFIX))
        self.assertTrue(cu.AI_EXPLAIN_STYLE_PREFIX_PLAIN.startswith(cu.AI_EXPLAIN_STYLE_PREFIX))
        self.assertIn(cu.AI_EXPLAIN_STYLE_TAIL, cu.AI_EXPLAIN_STYLE_TAIL_PLAIN)
        self.assertIn(cu.AI_EXPLAIN_STYLE_TAIL, cu.AI_EXPLAIN_STYLE_TAIL_ARCH)


# ================================================================ ③ 비건축 — 건축 낱말 0 + 핵심 피사체
class NonArchPromptTest(unittest.TestCase):
    CASES = (
        (CAR_TITLE, ("매일 출퇴근길에 타는 승용차 지붕을", "차체를 낮추면 바람을 뚫고 나가는",
                     "이 고작 15cm라는 짧은 길이 차이 때문에"), ("sedan car", "car")),
        (WASH_TITLE, ("탈수 때 드럼이 좌우로 흔들립니다", "세탁기가 흔들려 옆으로 걸어갑니다"),
         ("washing machine",)),
        (FENCE_TITLE, ("강풍이 철판 표면을 밀어붙입니다", "대각선 버팀 파이프가 힘을 받아냅니다"),
         ("hoarding fence", "fence")),
    )

    def test_prompts_have_no_architecture_words_and_core_subject(self):
        for topic, texts, must in self.CASES:
            for text in texts:
                for k in range(cu.AI_SHOT_COUNT):
                    shot = cu.ai_shot_for_order(k)
                    p = cu.ai_prompt_for_cut(text, topic=topic, index=k, shot=shot)
                    pos = _positive(p)
                    low = pos.lower()
                    for bad in BANNED_POSITIVE:
                        self.assertNotIn(bad, low, "%s ← %s (shot %s)" % (bad, text, shot["id"]))
                    self.assertIn("VIDEO SUBJECT", p)
                    self.assertTrue(any(m in low for m in must), "%s ← %s" % (must, text))
                    # 금지 지시가 프롬프트 안에 실제로 있고 잘리지 않았다(1400자 상한)
                    for mk in NO_BUILDING_MARKS:
                        self.assertIn(mk.lower(), p.lower(), mk)
                    self.assertLessEqual(len(p), 1400)
                    self.assertTrue(p.endswith("no other place."), p[-80:])
                    # CAMERA SHOT · 16:9 · 글자 금지 계약 유지
                    self.assertIn("CAMERA SHOT", p)
                    self.assertIn("16:9", p)
                    self.assertIn("no letters", p)
                    self.assertIn(shot["en"][:30], p)

    def test_angle_wording_uses_subject_for_non_arch(self):
        for k in range(cu.AI_SHOT_COUNT):
            shot = cu.ai_shot_for_order(k)
            p = cu.ai_prompt_for_cut("승용차 지붕을", topic=CAR_TITLE, index=k, shot=shot)
            shot_part = p.split("CAMERA SHOT", 1)[1].split("Scene:", 1)[0]
            low = shot_part.lower()
            self.assertNotIn(" the structure", low, shot["id"])
            self.assertNotIn("the interior", low, shot["id"])
            self.assertNotIn("site plan", low, shot["id"])
        # 건축 주제는 기존 앵글 문구 그대로
        p2 = cu.ai_prompt_for_cut("케이블이 끊어집니다", topic=ELEV_TITLE, index=1,
                                  shot=cu.ai_shot_for_order(1))
        self.assertIn("looking up at the structure", p2)

    def test_negative_for_non_arch_includes_building(self):
        for topic in (CAR_TITLE, WASH_TITLE, FENCE_TITLE):
            neg = cu.ai_negative_for(topic)
            for w in ("building", "apartment", "house", "architectural model", "skyscraper",
                      "unrelated facility"):
                self.assertIn(w, neg, "%s ← %s" % (w, topic))

    def test_fence_wind_wording_does_not_leak_to_car(self):
        p = cu.ai_prompt_for_cut("차체를 낮추면 바람을 뚫고 나가는", topic=CAR_TITLE, index=4,
                                 shot=cu.ai_shot_for_order(3))
        pos = _positive(p).lower()
        self.assertNotIn("fence", pos)
        self.assertIn("car body shell", pos)
        self.assertIn("wind-flow arrows", pos)
        # 가림막 주제에서는 기존 가림막 바람 묘사 그대로
        p2 = cu.ai_prompt_for_cut("바람이 철판 표면을 밀어붙입니다", topic=FENCE_TITLE, index=4,
                                  shot=cu.ai_shot_for_order(3))
        self.assertIn("fence surface", _positive(p2).lower())

    def test_arch_terms_filtered_from_non_arch_scene(self):
        # 대사에 '창문' 이 나와도 승용차 주제에서는 건축 창틀 묘사를 쓰지 않는다
        p = cu.ai_prompt_for_cut("창문을 열고 차에 타는 순간", topic=CAR_TITLE, index=1,
                                 shot=cu.ai_shot_for_order(0))
        self.assertNotIn("window frame", _positive(p).lower())
        self.assertIn("sedan car", _positive(p).lower())


# ================================================================ ④ 건축 주제 — 정상 동작
class ArchPromptTest(unittest.TestCase):
    def test_arch_topics_keep_architecture_style(self):
        for topic, text, need in (
                (ELEV_TITLE, "조속기가 회전을 감지해 레일을 잡습니다", ("elevator", "apartment building")),
                (BLDG_TITLE, "태풍이 빌딩을 밀어붙입니다", ("skyscraper", "high-rise building"))):
            for k in range(cu.AI_SHOT_COUNT):
                shot = cu.ai_shot_for_order(k)
                p = cu.ai_prompt_for_cut(text, topic=topic, index=k, shot=shot)
                self.assertIn("architecture explainer video", p)
                self.assertIn("clean architectural and engineering cutaway", p)
                self.assertNotIn("NO BUILDING", p)
                self.assertIn(shot["en"][:30], p)
                self.assertLessEqual(len(p), 1400)
                low = p.lower()
                self.assertTrue(any(n in low for n in need), "%s ← %s" % (need, topic))

    def test_arch_negative_has_no_building_ban(self):
        for topic in (ELEV_TITLE, BLDG_TITLE):
            neg = cu.ai_negative_for(topic)
            self.assertNotIn("architectural model", neg)
            self.assertNotIn("apartment building", neg)
            self.assertNotIn("houses", neg)

    def test_subject_anchor(self):
        self.assertIn("sedan car", cu.subject_anchor_en(cu.subject_phrase(CAR_TITLE)))
        self.assertIn("washing machine", cu.subject_anchor_en(cu.subject_phrase(WASH_TITLE)))
        self.assertIn("hoarding fence", cu.subject_anchor_en("높이 3m 공사장 철판 가림막"))
        self.assertIn("apartment building", cu.subject_anchor_en("아파트 15층 엘리베이터"))
        b = cu.subject_anchor_en(cu.subject_phrase(BLDG_TITLE)).lower()
        self.assertIn("skyscraper", b)
        self.assertNotIn("fence", b)


# ================================================================ ⑤ 유료 실패 → 무료 폴백 같은 프롬프트 · 사유 기록
class PaidFallbackPromptTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2375_paid_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _job(self, n_scenes=6):
        tp = cu.templates(CAR_TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(n_scenes):
            t = ("매일 출퇴근길에 타는 승용차 지붕을 15cm 낮추면 과속방지턱에서 바닥을 긁습니다. "
                 "차체를 낮추면 바람을 뚫고 나가는 공기저항은 줄지만 서스펜션과 엔진 오일팬 공간이 모자랍니다.")
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": t})
            sents = []
            for k, p in enumerate(re.split(r"(?<=[.?!])\s+", t)):
                if not p:
                    continue
                if not p.rstrip().endswith((".", "?", "!")):
                    p = p.rstrip() + "."
                sents.append({"text": p.strip(), "start": round(k * 2.4, 3), "end": round((k + 1) * 2.4, 3)})
            narr.append({"text": t, "duration": round(len(sents) * 2.4, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 2.4 + 0.6, 2), "cues": []})
        board = {"preset": "curiosity", "title": CAR_TITLE, "slides": slides}
        stills = hm.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    def test_paid_all_fail_free_retry_uses_same_topic_prompt_and_logs_reason(self):
        board, scenes, narr, sp, stills = self._job(6)
        state = {"paid": 0, "free": 0, "paid_prompts": [], "free_prompts": []}
        logs = []

        class FailPaid(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                state["paid"] += 1
                state["paid_prompts"].append((prompt, negative))
                return {"ok": False, "path": "", "error": "무료/분당 한도를 넘었습니다 (RESOURCE_EXHAUSTED)"}

        class OkFree(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                state["free"] += 1
                state["free_prompts"].append((prompt, negative))
                _pattern(path, seed=31 + state["free"], w=1280, h=720)
                return {"ok": True, "path": path, "engine": "Pollinations FLUX (키 없이 무료 0원)",
                        "engineKey": "pollinations", "seconds": 0.1}

        settings = {"explainImageEngine": "nano3", "paidExplainCount": 3,
                    "paidGeminiKey": "K", "paidExplainBudgetWon": 5000}
        cuts, plan, info = hm.expand_cuts(
            board, scenes, narr, sp, stills, self.td, log=logs.append, videos=False,
            max_seg=5.3, min_seg=3.0, settings=settings, xfade=0.0,
            should_stop=lambda: False, no_stock=True,
            paid_ai_generator=FailPaid(), ai_generator=OkFree())
        ai = info.get("aiExplain") or {}
        self.assertEqual(ai.get("selected"), 3)
        self.assertEqual(state["paid"], 3)
        self.assertEqual(state["free"], 3)
        self.assertEqual(ai.get("generated"), 3)
        self.assertEqual(ai.get("retriedFree"), 3)
        self.assertEqual(ai.get("paidGenerated"), 0)
        # 유료·무료 프롬프트 둘 다 같은 주제 맞춤 프롬프트 — 건축 낱말 0 · 승용차 피사체 · 건물 금지
        for who, rows in (("paid", state["paid_prompts"]), ("free", state["free_prompts"])):
            for prompt, negative in rows:
                pos = _positive(prompt).lower()
                for bad in BANNED_POSITIVE:
                    self.assertNotIn(bad, pos, "%s: %s" % (who, bad))
                self.assertIn("sedan car", pos)
                self.assertIn("NO BUILDING", prompt)
                self.assertIn("VIDEO SUBJECT", prompt)
                self.assertIn("building", negative.lower())
                self.assertIn("architectural model", negative.lower())
        # 앵글은 무료 재시도에서 한 칸 넘어간다(연속 같은 구도 0) — 다른 점은 각도뿐, 주제는 같다
        for (pp, _), (fp, _) in zip(state["paid_prompts"], state["free_prompts"]):
            self.assertIn(cu.subject_phrase(CAR_TITLE), pp)
            self.assertIn(cu.subject_phrase(CAR_TITLE), fp)
            self.assertEqual(pp.split("CAMERA SHOT", 1)[0], fp.split("CAMERA SHOT", 1)[0])
        # 유료 실패 사유가 기록·로그에 남는다
        errs = ai.get("paidErrors") or []
        self.assertEqual(len(errs), 3)
        self.assertIn("RESOURCE_EXHAUSTED", errs[0].get("error") or "")
        joined = "\n".join(str(x) for x in logs)
        self.assertIn("유료 실패", joined)
        self.assertIn("RESOURCE_EXHAUSTED", joined)
        self.assertIn("0원 무료 재시도 성공", joined)


# ================================================================ ⑥ 이전 기능 보존
class PreserveOldTest(unittest.TestCase):
    def test_v2372_v2373_v2374_intact(self):
        c = _read(os.path.join("engine", "curiosity.py"))
        self.assertEqual([s["id"] for s in cu.AI_SHOT_ANGLES],
                         ["street_wide", "low_front", "joint_closeup", "ground_section",
                          "top_down", "force_view", "human_scale", "contrast"])
        self.assertIn("def select_paid_explain_cuts(", c)
        self.assertIn("def select_ai_cuts(", c)
        h = _read(os.path.join("engine", "health.py"))
        self.assertIn("def repair_similar_shots", h)
        self.assertIn("def reframe_picture", h)
        self.assertIn("similarRepair", h)
        self.assertIn("shorts_hook_mod.cliffhanger", _read("서버.py"))
        # 전 시험 회귀는 별도 전체 실행으로 확인(이 시험은 계약만 고정)
        self.assertNotIn("isometric", cu.AI_EXPLAIN_STYLE_PREFIX.lower())


if __name__ == "__main__":
    unittest.main()
