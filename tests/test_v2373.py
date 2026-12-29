# -*- coding: utf-8 -*-
"""v2.3.73 — 🛠 연속 유사 구도 자동 수리(0원 재조립 루프) + 옛 채널·프리셋 라벨 수리 + 차단 시 미리보기 배달.

    python -m unittest tests.test_v2373 -v

성재님 2026-12-29 — 집 PC `영상공장 v2.3.72` 승용차 편(`auto261229-151205-374`) 화면:
  `15:12:05 1편 주제: 평범한 승용차는 왜 스포츠카처럼 낮고 넓게 안 만들까? ['중장년 건강·몸 신호 50%']`
  `15:12:05 유튜브 연결 확인 ✓ (건강 도표 전용 채널) — 편마다 자동 업로드합니다`
  `15:48:59 1편 실패: [자동 문지기] 업로드 차단 — 엄격 품질 게이트 — 연속 유사 구도(같은 앵글) 2컷 — 컷 4, 7, 10, 13, 16, 18, 21, 24`
  (36분 55초 소모 · 381초 본편은 완성됐지만 검수 미리보기가 없다)

실제 heartbeat(`sync/history_state.json`) 기록:
  · 25장면 · 원본 그림 18장(사진 컷 18 · 0원 도면 그래픽 7장면) · 지각 중복 0컷 · 그림 있는 장면 25/25
  · 0원 도면 7컷을 건너뛰고 이웃한 AI 그림끼리 지각 해시(dHash/aHash)가 같은 쌍이
    (low_front→joint_closeup) · (ground_section→top_down) · (force_view→human_scale) · (contrast→street_wide)
    네 순서쌍으로 정확히 반복 → 컷 4, 7, 10, 13, 16, 18, 21, 24 (8쌍).

검증 핵심
· 원인: 앵글 id 는 달랐고(8앵글 로테이션 정상) 지각 해시가 겹쳤다 · 앵글 id 없는 컷 뒤에서 prev_shot 이 남던 버그 수정 ·
  strict_visual_report 사유에 원인(같은 앵글 N쌍 · 지각 유사 M쌍)을 남긴다 · 문지기 기준(임계치)은 그대로.
· 자동 수리: 렌더 조립 전(plan_specs 확정 직후) repair_similar_shots 가 게이트와 같은 strict_visual_report 를 먼저 돌려
  걸린 컷을 ① 0원 재구도 크롭(reframe_picture) → ② 0원 도면 그래픽(graphic_slide) 순으로 바꿔 다시 검사(루프).
  다른 그림과 지각 해시가 겹치지 않는 후보만 채택 · 원본 파일은 그대로 두고 새 파일로.
· 차단은 유지(업로드 금지 · youtube_upload 만 막음): _quality_gate 차단은 RuntimeError 로 제작을 실패시키지 않고
  uploadBlocked 로 넘겨 run_batch 가 업로드만 건너뛰고 검수 미리보기(콘택트시트·검수보고)를 배달한다.
· 라벨: '건강 도표 전용 채널' · '중장년 건강·몸 신호 50%' · '건강·운동 도표' 옛 라벨 대신
  실제 channelId 프로필 이름(알고보면 TV · 머니체크 TV)과 preset 이름(일상·도시 원리 …)으로 출력.
· 버전 2.3.73 · zip sha256 · README · 이전 기능 그대로.
"""
import hashlib
import importlib.util
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw          # noqa: E402

from engine import channels as ch_mod     # noqa: E402
from engine import curiosity as cu        # noqa: E402
from engine import health as hm           # noqa: E402
from engine import quality_guard as qg    # noqa: E402
from engine import version as version_mod  # noqa: E402

TITLE = "평범한 승용차는 왜 스포츠카처럼 낮고 넓게 안 만들까?"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _busy(path, seed, quality=92):
    """시드마다 판이 크게 다른 무늬 그림(지각 해시가 서로 다르다)."""
    import numpy as np
    rng = np.random.RandomState(int(seed) % 100000 + 1)
    arr = rng.randint(0, 256, (24, 40, 3)).astype("uint8")
    im = Image.fromarray(arr).resize((640, 360), Image.NEAREST)
    im.save(path, "JPEG", quality=quality)
    return path


def _plate(path, seed):
    """AI 설명 그림처럼 밝은 바탕 + 가운데 물체(시드마다 자리·크기가 다르다)."""
    random.seed(int(seed))
    im = Image.new("RGB", (640, 360), (246, 242, 234))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(360 * 0.72), 640, 360], fill=(222, 216, 204))
    cx = 0.30 + (seed % 5) * 0.09
    cy = 0.42 + (seed % 3) * 0.06
    w = 120 + (seed % 4) * 24
    h = 70 + (seed % 3) * 18
    d.rounded_rectangle([int(640 * cx) - w // 2, int(360 * cy) - h // 2,
                         int(640 * cx) + w // 2, int(360 * cy) + h // 2],
                        radius=10, fill=(70 + (seed % 7) * 12, 100, 140), outline=(40, 50, 70), width=4)
    d.ellipse([int(640 * cx) - 30, int(360 * cy) - 20, int(640 * cx) + 30, int(360 * cy) + 20],
              fill=(200, 90 + (seed % 5) * 10, 60))
    im.save(path, "JPEG", quality=92)
    return path


def _load_server():
    spec = importlib.util.spec_from_file_location("hm_server_2373", os.path.join(ROOT, "서버.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hm_server_2373"] = mod
    spec.loader.exec_module(mod)
    return mod


# ================================================================ ① 버전 · 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2373_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 73))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("유사 구도", "자동 수리", "reframe", "uploadBlocked", "알고보면 TV", "미리보기"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.73 자세히", readme)
        self.assertIn("## v2.3.72 자세히", readme)

    def test_contract_lines(self):
        h = _read("engine/health.py")
        for line in ("def repair_similar_shots(", "def reframe_picture(", "SIMILAR_REPAIR_ROUNDS",
                     "_REFRAME_PLAN", "def _plan_visual_records(", "repair_similar_shots(",
                     "similarRepair", "ai_shot_base", "ai_reframe"):
            self.assertIn(line, h, line)
        q = _read("engine/quality_guard.py")
        for line in ("def strict_visual_report(", "지각 유사(dHash·aHash)", "prev_shot = shot",
                     "STRICT_SIMILAR_RUN_MAX"):
            self.assertIn(line, q, line)
        s = _read("서버.py")
        for line in ("def _channel_log_label(", "def _mode_log_line(", "def _resolved_channel(",
                     'qgate["uploadBlocked"] = _qblk_q', 'qgate.get("uploadBlocked") or ""',
                     "presetLabel", '"preset": "curiosity"', "% _ch_log"):
            self.assertIn(line, s, line)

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
            self.assertIn("히스토리메이커/engine/health.py", names)
            self.assertIn("히스토리메이커/tests/test_v2373.py", names)
            ver = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % cur, ver)
            hsrc = z.read("히스토리메이커/engine/health.py").decode("utf-8")
            self.assertIn("def repair_similar_shots(", hsrc)
            ssrc = z.read("히스토리메이커/서버.py").decode("utf-8")
            self.assertIn("def _channel_log_label(", ssrc)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % cur, " ".join(names))

    def test_previous_features_intact(self):
        self.assertIn("def strict_visual_report(", _read("engine/quality_guard.py"))
        self.assertIn("def _curiosity_image_led(", _read("engine/health.py"))
        self.assertIn("def build_cut_motion(", _read("engine/narration_motion.py"))
        self.assertIn("AI_SHOT_ANGLES", _read("engine/curiosity.py"))


# ================================================================ ② 게이트 원인 진단 · prev_shot 버그
class GateCauseTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2373_cause_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _ai(self, cut, scene, shot, seed, d=14.0):
        p = _plate(os.path.join(self.td, "ai_%03d.jpg" % cut), seed=seed)
        return {"cut_no": cut, "scene": scene, "path": p, "kind": "photo", "photo": True,
                "ai_explain": True, "asset_kind": "ai_explain", "photo_path": p,
                "ai_shot": shot, "seg": d, "text": "문장 %d" % cut}

    def _photo(self, cut, scene, seed, d=14.0):
        p = _busy(os.path.join(self.td, "ph_%03d.jpg" % cut), seed=seed)
        return {"cut_no": cut, "scene": scene, "path": p, "kind": "photo", "photo": True,
                "photo_path": p, "ai_shot": "", "seg": d, "text": "실사 %d" % cut}

    def _graphic(self, cut, scene, seed, d=14.0):
        p = _busy(os.path.join(self.td, "gr_%03d.jpg" % cut), seed=seed)
        return {"cut_no": cut, "scene": scene, "path": p, "kind": "diagram", "photo": False,
                "narration_graphic": True, "graphic_path": p, "ai_shot": "", "seg": d, "text": "도면"}

    def test_reason_separates_same_angle_and_perceptual(self):
        # 같은 앵글 id 두 컷(그림은 서로 다름) → 원인 '같은 앵글'
        recs = [self._ai(1, 0, "low_front", seed=1), self._ai(2, 1, "low_front", seed=2)]
        rep = qg.strict_visual_report(recs, scene_count=2)
        self.assertTrue(rep["blocked"])
        txt = " · ".join(rep["reasons"])
        self.assertIn("연속 유사 구도", txt)
        self.assertIn("같은 앵글 1쌍", txt)
        self.assertEqual(rep["similarPairs"][0]["how"], "shot:low_front")
        # 앵글 id 는 다르고 그림이 같은(지각 유사) 두 컷 → 원인 '지각 유사'
        recs2 = [self._ai(1, 0, "low_front", seed=7), self._ai(2, 1, "joint_closeup", seed=7)]
        rep2 = qg.strict_visual_report(recs2, scene_count=2)
        self.assertTrue(rep2["blocked"])
        txt2 = " · ".join(rep2["reasons"])
        self.assertIn("지각 유사(dHash·aHash) 1쌍", txt2)
        self.assertEqual(rep2["similarPairs"][0]["how"], "dHash")

    def test_shotless_cut_resets_prev_shot(self):
        # v2.3.73 — 앵글 id 가 없는 컷(실사·도면) 뒤에서는 앞의 앵글 id 를 물려받지 않는다(오탐 수정)
        recs = [self._ai(1, 0, "street_wide", seed=1), self._photo(2, 1, seed=99),
                self._ai(3, 2, "street_wide", seed=2)]
        rep = qg.strict_visual_report(recs, scene_count=3)
        self.assertEqual(rep["similarPairs"], [])
        self.assertEqual(rep["similarRunMax"], 1)
        self.assertFalse(any("연속 유사 구도" in r for r in rep["reasons"]), rep["reasons"])


# ================================================================ ③ 0원 재구도 크롭
class ReframeTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2373_reframe_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_reframe_changes_view_and_keeps_original(self):
        src = _plate(os.path.join(self.td, "src.jpg"), seed=3)
        before = os.path.getsize(src)
        row = []
        for k in range(len(hm._REFRAME_PLAN)):
            dst = os.path.join(self.td, "r_%d.jpg" % k)
            res = hm.reframe_picture(src, dst, variant=k)
            self.assertTrue(res.get("ok"), res)
            self.assertTrue(os.path.isfile(dst))
            with Image.open(dst) as im:
                self.assertEqual(im.size, (640, 360))
            row.append(not qg.perceptual_same(qg.perceptual_info(src), qg.perceptual_info(dst)))
        # 원본은 그대로 보존(새 파일로 만든다)
        self.assertEqual(os.path.getsize(src), before)
        self.assertTrue(any(row), row)
        self.assertTrue(hm.reframe_picture(os.path.join(self.td, "nope.jpg"),
                                           os.path.join(self.td, "x.jpg"))["ok"] is False)


# ================================================================ ④ 자동 수리 루프 (실패 재현 → 1회차 해결)
def _failed_layout(td):
    """실패한 승용차 편과 같은 배치: 25장면 · AI 18컷 + 0원 도면 7컷(컷 3,6,9,12,15,20,23)
    · 이웃한 지각 유사 쌍이 컷 4,7,10,13,16,18,21,24 로 반복되게 그림을 만든다."""
    ai_dir = os.path.join(td, "ai_explain")
    os.makedirs(ai_dir, exist_ok=True)
    shots = [cu.ai_shot_for_order(i)["id"] for i in range(18)]
    # p_rank 1↔2, 3↔4, 5↔6 … (0-based) 가 같은 그림 → 컷 4/7/10/13/16/18/21/24 가 지각 유사
    seed_for = {}
    for a in (1, 3, 5, 7, 9, 11, 13, 15):
        seed_for[a] = 400 + a
        seed_for[a + 1] = 400 + a
    for p in range(18):
        seed_for.setdefault(p, 900 + p)
    graph_cuts = (3, 6, 9, 12, 15, 20, 23)
    plan_specs, ai_i = [], 0
    for cut in range(1, 26):
        if cut in graph_cuts:
            gp = os.path.join(td, "graphics", "graphic_%03d.png" % cut)
            os.makedirs(os.path.dirname(gp), exist_ok=True)
            _busy(gp, 300 + cut)
            spec = {"slide": {"type": "photo", "photo": gp, "narration_graphic": True,
                              "graphic_kind": "dimension"},
                    "kind": "diagram", "text": "도면 문장 %d" % cut, "seg": {"seg": 14.0},
                    "_narration_graphic": True}
        else:
            p = os.path.join(ai_dir, "ai_cut_%03d.jpg" % (ai_i + 1))
            # 같은 시드의 쌍은 바이트만 살짝 다른(품질 90/96) 시각적으로 같은 그림 — 실패 편과 같은 지각 유사
            q = 90 if (ai_i in seed_for and seed_for[ai_i] < 500 and ai_i % 2 == 1) else 96
            _busy(p, seed=seed_for[ai_i], quality=q)
            spec = {"slide": {"type": "photo", "photo": p, "ai_explain": True,
                              "ai_engine": "Nano Banana 3", "ai_shot": shots[ai_i]},
                    "kind": "photo", "text": "핵심 원리 문장 %d" % cut, "seg": {"seg": 14.0}}
            ai_i += 1
        plan_specs.append([spec])
    return plan_specs


class RepairLoopTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2373_repair_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_failed_layout_is_reproduced_and_repaired(self):
        plan_specs = _failed_layout(self.td)
        before = qg.strict_visual_report(hm._plan_visual_records(plan_specs), scene_count=25)
        self.assertTrue(before["blocked"])
        self.assertEqual([p["cut"] for p in before["similarPairs"]],
                         [4, 7, 10, 13, 16, 18, 21, 24])
        old_paths = [s[0]["slide"]["photo"] for s in plan_specs]
        out = hm.repair_similar_shots(plan_specs, self.td, topic=TITLE, log=lambda *_: None)
        self.assertTrue(out["enabled"])
        self.assertEqual(out["unresolved"], [])
        self.assertGreaterEqual(out["rounds"], 1)
        self.assertGreater(len(out["reframed"]), 0)
        # 재구도한 컷은 새 파일 · 원본 파일 보존 · 앵글 표기는 원래 앵글 + _rN (같은 앵글 id 로 남지 않게)
        for r in out["reframed"]:
            self.assertTrue(os.path.isfile(os.path.join(self.td, "ai_explain", "reframe", r["to"])))
            self.assertTrue(os.path.isfile(os.path.join(self.td, "ai_explain", r["from"])))
            self.assertRegex(r["shot"], r"^[a-z_]+_r\d+$")
        # 게이트 통과 · 원본 그림 반복 가드도 통과(고유 그림 · 지각 중복 0)
        after = qg.strict_visual_report(hm._plan_visual_records(plan_specs), scene_count=25)
        self.assertFalse(after["blocked"], after["reasons"])
        self.assertEqual(after["similarPairs"], [])
        self.assertEqual(after["pictureSceneCount"], 25)
        sr = qg.source_image_report(hm._plan_visual_records(plan_specs), scene_count=25,
                                    no_stock=True, curiosity=True)
        self.assertFalse(sr["blocked"], sr["reasons"])
        self.assertEqual(sr["perceptualDuplicateCount"], 0)
        self.assertTrue(str(out["line"]).startswith("연속 유사 구도 자동 수리"))

    def test_no_similar_means_no_change(self):
        plan_specs = _failed_layout(self.td)
        # 먼저 수리해 두고 다시 부르면 바뀌는 컷 0
        hm.repair_similar_shots(plan_specs, self.td, topic=TITLE, log=lambda *_: None)
        again = hm.repair_similar_shots(plan_specs, self.td, topic=TITLE, log=lambda *_: None)
        self.assertEqual(again["rounds"], 0)
        self.assertEqual(again["reframed"], [])
        self.assertEqual(again["toGraphic"], [])
        self.assertIn("걸린 컷 0", again["line"])

    def test_reframe_failure_falls_back_to_zero_won_graphic(self):
        plan_specs = _failed_layout(self.td)
        with mock.patch.object(hm, "reframe_picture", return_value={"ok": False, "error": "x"}):
            out = hm.repair_similar_shots(plan_specs, self.td, topic=TITLE, log=lambda *_: None)
        self.assertEqual(out["unresolved"], [])
        self.assertGreater(len(out["toGraphic"]), 0)
        self.assertEqual(len(out["reframed"]), 0)
        after = qg.strict_visual_report(hm._plan_visual_records(plan_specs), scene_count=25)
        self.assertFalse(after["blocked"], after["reasons"])
        # 도면으로 바꿔도 원본 그림 반복 가드(고유 그림 · 그림 있는 장면)는 통과해야 한다
        sr = qg.source_image_report(hm._plan_visual_records(plan_specs), scene_count=25,
                                    no_stock=True, curiosity=True)
        self.assertFalse(sr["blocked"], sr["reasons"])
        self.assertEqual(sr["visualSceneCoverage"], 1.0)
        # 도면으로 바뀐 컷은 narration_graphic · kind diagram · 그림 파일 존재
        by_cut = {}
        cno = 0
        for specs in plan_specs:
            for sp in specs:
                cno += 1
                by_cut[cno] = sp
        for row in out["toGraphic"]:
            sp = by_cut[row["cut"]]
            self.assertEqual(sp["kind"], "diagram")
            self.assertTrue(sp.get("_narration_graphic"))
            self.assertTrue(os.path.isfile(sp["slide"]["photo"]))
            self.assertFalse(sp["slide"].get("ai_explain"))


# ================================================================ ⑤ expand_cuts 실제 연결 (유사 컷 → 자동 수리)
class ExpandCutsRepairIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2373_exp_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _job(self, n_scenes=8):
        tp = cu.templates(TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(n_scenes):
            t = ("평범한 승용차는 왜 스포츠카처럼 낮고 넓게 안 만들죠. 차체 바닥 아래 공기 흐름이 "
                 "압력을 만들어 무게를 누릅니다. 낮고 넓은 차체가 공기 저항을 줄입니다.")
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": t})
            sents = []
            for k, p in enumerate(t.replace(".", ". ").split(". ")):
                p = p.strip()
                if not p:
                    continue
                if not p.endswith((".", "?", "!")):
                    p = p + "."
                sents.append({"text": p, "start": round(k * 2.4, 3), "end": round((k + 1) * 2.4, 3)})
            narr.append({"text": t, "duration": round(len(sents) * 2.4, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 2.4 + 0.6, 2), "cues": []})
        board = {"preset": "curiosity", "title": TITLE, "slides": slides}
        stills = hm.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    def test_adjacent_similar_ai_cuts_are_repaired_before_gate(self):
        board, scenes, narr, sp, stills = self._job(6)
        state = {"n": 0}

        class FakePaid(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                state["n"] += 1
                # v2.3.72 실패 재현 — 이웃한 AI 컷 두 장(p_rank 1↔2)을 시각적으로 같은 그림으로
                if state["n"] in (2, 3):
                    _busy(path, seed=77, quality=90 if state["n"] == 2 else 96)
                else:
                    _busy(path, seed=state["n"] + 100)
                return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                        "engineKey": "nano3", "seconds": 0.1, "cost": 71, "usd": 0.0504}

        settings = {"explainImageEngine": "nano3", "paidExplainCount": 6,
                    "paidGeminiKey": "K", "paidExplainBudgetWon": 5000}
        cuts, plan, info = hm.expand_cuts(
            board, scenes, narr, sp, stills, self.td, log=lambda *_: None, videos=False,
            max_seg=5.3, min_seg=3.0, settings=settings, xfade=0.0,
            should_stop=lambda: False, no_stock=True, paid_ai_generator=FakePaid())
        sr_rep = info.get("similarRepair") or {}
        self.assertTrue(sr_rep.get("enabled"))
        self.assertEqual(sr_rep.get("unresolved") or [], [])
        self.assertGreater(len(sr_rep.get("reframed") or []), 0)
        st = qg.strict_visual_report(cuts, scene_count=len(scenes))
        self.assertFalse(st["blocked"], st["reasons"])
        self.assertEqual(st["similarPairs"], [])
        sr = info.get("sourceImage") or {}
        self.assertFalse(sr.get("blocked"), sr.get("reasons"))
        # 재구도한 컷 기록에 앵글 변형 id · 재구도 정보가 남는다
        reframed = [c for c in cuts if isinstance(c.get("ai_reframe"), dict)]
        self.assertGreater(len(reframed), 0)
        for c in reframed:
            self.assertTrue(os.path.isfile(str(c.get("photo_path") or "")))
            self.assertRegex(str(c.get("ai_shot") or ""), r"_r\d+$")


# ================================================================ ⑥ 차단 시 미리보기 배달 · 라벨 수리
class ServerBlockAndLabelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2373_srv_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.srv.util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        self.srv.util.BASE = self.td
        s = dict(self.srv.util.DEFAULT_SETTINGS)
        s["geminiKeys"] = ["FAKE"]
        self.srv.util.save_settings(s)
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None

    def tearDown(self):
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None

    def test_channel_and_mode_labels_use_real_channel(self):
        self.assertEqual(self.srv._channel_log_label("health", "algobomyeon"), "알고보면 TV")
        self.assertEqual(self.srv._channel_log_label("health", "moneycheck"), "머니체크 TV")
        self.assertEqual(self.srv._channel_log_label("history"), "역사 다큐")
        line = self.srv._mode_log_line("health", "curiosity",
                                       channel=ch_mod.ALGOBOMYEON)
        self.assertIn("알고보면 TV", line)
        self.assertIn("일상·도시 원리", line)
        self.assertNotIn("건강", line)
        line2 = self.srv._mode_log_line("health", "squat", channel=ch_mod.MONEY_TAX)
        self.assertIn("머니체크 TV", line2)
        self.assertNotIn("건강·운동 도표", line2)

    def test_start_auto_batch_curiosity_given_topic_has_no_old_health_axis_label(self):
        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                pass

            def start(self):
                return None

        with mock.patch.object(self.srv.threading, "Thread", DummyThread), \
                mock.patch.object(self.srv.topics_mod, "remember_topics", return_value=None):
            code, out = self.srv.start_auto_batch({
                "count": 1, "action": "local", "minutes": 5, "sceneSec": 12,
                "mode": "health", "channelId": "algobomyeon", "input": TITLE})
        self.assertEqual(code, 200, out)
        t = out["topics"][0]
        self.assertEqual(t.get("axis"), "")
        self.assertIn("일상·도시 원리", str(t.get("presetLabel") or ""))
        b = self.srv.BATCHES[out["id"]]
        blob = "\n".join(b.logs)
        self.assertIn("1편 주제: %s [일상·도시 원리" % TITLE, blob)
        self.assertNotIn("중장년 건강·몸 신호", blob)
        self.assertNotIn("황금 3축", blob)
        self.assertIn("제작 모드: 알고보면 TV · 일상·도시 원리", blob)

    def test_run_batch_upload_blocked_logs_real_channel_and_skips_upload(self):
        batch = self.srv.BatchJob(
            [{"title": "t", "hook": ""}], 5,
            {"shorts": True, "sceneSec": 12, "mode": "health", "preset": "curiosity",
             "channelId": "algobomyeon"},
            {"action": "scheduled", "slots": ["2026-12-30T10:00"], "label": "x"})

        def fake_pipe(job, *a, **k):
            job.folder = os.path.join(self.td, "ep")
            os.makedirs(job.folder, exist_ok=True)
            job.result = {"title": "t", "folder": job.folder, "duration": 100,
                          "uploadBlocked": "[자동 문지기] 업로드 차단 — 엄격 품질 게이트 — 연속 유사 구도(같은 앵글) 2컷"}
            job.status = "done"

        shared = []
        with mock.patch.object(self.srv, "run_pipeline", side_effect=fake_pipe), \
                mock.patch.object(self.srv, "_share_later", side_effect=lambda *a, **k: shared.append(1)), \
                mock.patch.object(self.srv, "_yt_connected", return_value=True), \
                mock.patch.object(self.srv, "_call_upload_episode",
                                  side_effect=AssertionError("차단됐는데 업로드함")), \
                mock.patch.object(self.srv.auto_mod, "add_history", return_value=None), \
                mock.patch.object(self.srv.heartbeat_mod, "clear_failure", return_value=None), \
                mock.patch.object(self.srv, "_hb_failure", return_value=None):
            self.srv.run_batch(batch)
        blob = "\n".join(batch.logs)
        self.assertIn("유튜브 연결 확인 ✓ (알고보면 TV 전용 채널)", blob)
        self.assertNotIn("건강 도표 전용", blob)
        self.assertIn("자동 문지기 차단 — 유튜브 업로드를 건너뛰고 검수 미리보기를 배달합니다", blob)
        self.assertEqual(batch.episodes[0]["upload"]["status"], "skipped")
        self.assertTrue(shared, "차단된 편도 검수 미리보기를 배달해야 한다")
        self.assertEqual(batch.status, "done")
        self.assertIn("업로드 차단 1편", batch.message)

    def test_pipeline_source_marks_upload_blocked_instead_of_raising(self):
        src = _read("서버.py")
        i = src.index("qgate[\"uploadBlocked\"] = _qblk_q")
        j = src.index("v2.3.57 — ④ 첫 15초 이탈 방지 게이트")
        block = src[src.rindex("_qblk_q = (", 0, i):j]
        self.assertIn("업로드만 막고", block)
        self.assertNotIn("raise RuntimeError", block)
        self.assertIn('"[자동 문지기] 업로드 차단 — "', block)
        # 결과 dict 의 uploadBlocked 가 품질 게이트 차단 사유도 싣는다
        self.assertIn('"uploadBlocked": str(qgate.get("selfQaBlockReason") or qgate.get("uploadBlocked") or "")', src)
        # 검수보고는 strictGateBlocked 만으로도 uploadBlocked 경고를 낸다(기존 v2.3.72 계약 유지)
        sh = _read("engine/share.py")
        self.assertIn("rep[\"uploadBlocked\"] = \"엄격 품질 게이트 — \"", sh)


if __name__ == "__main__":
    unittest.main()
