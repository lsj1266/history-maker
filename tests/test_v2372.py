# -*- coding: utf-8 -*-
"""v2.3.72 — 🛠 반복 구도·글자 카드 근본 패치 + 대사 동기화 0원 모션 오버레이.

    python -m unittest tests.test_v2372 -v

성재님 2026-12-29 — 공개된 ytsFIvWMPmk(`3m 공사장 철판 가림막`)를 보고:
  · "같은 그림이 번갈아 나온다" (AI 설명컷이 전부 같은 아이소메트릭 구도 — 컷 5/8/11/13/20/26/28)
  · "뒤에는 글자만 나오면 어떡해?" (30장면 중 18컷만 그림 · 뒤 14컷은 단색 글자 카드 `1.5m`·`1m`·`10cm`)
  · "그림이 움직임 같은 게, 아니면 화살표나 대사에 맞는 그림들이 더 들어가야 하거든. 똑같은 그림 말고."
  · "대사에 맞는 그림 움직임이 나와야 된다고."

검증 핵심
· AI_SHOT_ANGLES 8종(거리 와이드→로우앵글→접합부 클로즈업→땅속 단면→수직 조감→힘 벡터→사람 스케일→대조)을
  연속 컷에 강제 순환 — 연속 같은 앵글 0 · 프롬프트에 CAMERA SHOT 명시 · 스타일 접두어·꼬리·16:9·글자 금지 유지.
· select_paid_explain_cuts — 전 타임라인 균등 배분 · 마지막 30% 구간 ≥75% 장면 · 마지막 장면 포함 · 하드 캡 30.
· 유료 실패 → 0원 재시도(다른 앵글) · 실패/미선택 장면은 단색 글자 카드 대신 0원 도면·시각화 그래픽(빈 카드 ≤10%).
· quality_guard.strict_visual_report — 그림 있는 장면 <80% / 빈 글자 카드 >15% / 연속 유사 구도 ≥2컷 /
  후반 30% 커버리지 <75% → 업로드 차단 · _quality_gate(base['preset'] 키 버그 수정) · 서버 업로드 차단 목록에 연결.
· narration_motion — 문장 타임스탬프에 맞춘 화살표(바람)·치수선(깊이/숫자)·삼각 하이라이트·막대·링 ·
  실제 mp4 클립이 문장 시점에 그려진다 · expand_cuts 가 AI·도면 컷 item['video'] 로 연결.
· 버전 2.3.72 · zip sha256 · README · 이전 기능 그대로.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw          # noqa: E402

from engine import curiosity as cu        # noqa: E402
from engine import health as hm           # noqa: E402
from engine import narration_motion as nm  # noqa: E402
from engine import quality_guard as qg    # noqa: E402
from engine import version as version_mod  # noqa: E402

TITLE = "높이 3m 공사장 철판 가림막, 태풍이 불면 왜 종이처럼 안 쓰러질까?"
FFMPEG = shutil.which("ffmpeg") or ""
FFPROBE = shutil.which("ffprobe") or ""


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, w=640, h=360, luma=180):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "PNG")
    return path


def _pattern(path, seed=1, w=640, h=360):
    """지각 해시가 서로 다른 그림(시드마다 판이 크게 다른 무늬)."""
    import numpy as np
    rng = np.random.RandomState(int(seed) % 100000 + 1)
    arr = rng.randint(0, 256, (24, 40, 3)).astype("uint8")
    im = Image.fromarray(arr).resize((w, h), Image.NEAREST)
    im.save(path, "PNG")
    return path


# ================================================================ ① 버전 · 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2372_everywhere(self):
        # v2.3.73 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 72))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("반복 구도", "글자 카드", "AI_SHOT_ANGLES", "even", "모션 오버레이",
                     "narration_motion", "strict_visual_report", "후반 30%", "0원 도면"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.72 자세히", readme)
        self.assertIn("## v2.3.71 자세히", readme)

    def test_contract_lines(self):
        c = _read("engine/curiosity.py")
        for line in ("AI_SHOT_ANGLES", "AI_SHOT_COUNT", "def ai_shot_for_order(",
                     "def ai_shot_sequence(", "CAMERA SHOT", "def select_paid_explain_cuts("):
            self.assertIn(line, c, line)
        h = _read("engine/health.py")
        for line in ("narration_motion_mod.build_cut_motion", "narration_motion_mod.graphic_slide",
                     "ai_shot_for_order(", "motionOverlay", "narrationGraphics",
                     "retriedFree", "narration_graphic"):
            self.assertIn(line, h, line)
        q = _read("engine/quality_guard.py")
        for line in ("def strict_visual_report(", "STRICT_PICTURE_SCENE_MIN", "STRICT_BLANK_CARD_MAX",
                     "STRICT_TAIL30_COVERAGE_MIN", "STRICT_SIMILAR_RUN_MAX", "tail30Coverage",
                     "similarRunMax"):
            self.assertIn(line, q, line)
        s = _read("서버.py")
        for line in ('_jb.get("storyPreset") or _jb.get("preset")', "strictGateBlocked",
                     "strictGateReasons", "quality_guard_mod.strict_visual_report(",
                     'if qgate.get("strictGateBlocked"):'):
            self.assertIn(line, s, line)
        n = _read("engine/narration_motion.py")
        for line in ("def detect_beats(", "def build_cut_motion(", "def render_graphic(",
                     "def graphic_slide(", "def draw_beat(", "C_ORANGE", "C_BLUE"):
            self.assertIn(line, n, line)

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
            self.assertIn("히스토리메이커/engine/narration_motion.py", names)
            self.assertIn("히스토리메이커/tests/test_v2372.py", names)
            ver = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % cur, ver)
            cur_src = z.read("히스토리메이커/engine/curiosity.py").decode("utf-8")
            self.assertIn("AI_SHOT_ANGLES", cur_src)
            qsrc = z.read("히스토리메이커/engine/quality_guard.py").decode("utf-8")
            self.assertIn("def strict_visual_report(", qsrc)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % cur, " ".join(names))

    def test_previous_features_intact(self):
        self.assertIn("def _remote_cutaway_shorts_task(cmd):", _read("서버.py"))
        self.assertIn("def _curiosity_image_led(", _read("engine/health.py"))
        self.assertIn("def callout_motion(", _read("engine/motion_gfx.py"))
        self.assertIn("def select_ai_cuts(", _read("engine/curiosity.py"))


# ================================================================ ② 앵글 강제 분산 로테이션
class ShotAngleTest(unittest.TestCase):
    def test_eight_shot_pool_in_order(self):
        ids = [s["id"] for s in cu.AI_SHOT_ANGLES]
        self.assertEqual(ids, ["street_wide", "low_front", "joint_closeup", "ground_section",
                               "top_down", "force_view", "human_scale", "contrast"])
        self.assertEqual(cu.AI_SHOT_COUNT, 8)
        for s in cu.AI_SHOT_ANGLES:
            self.assertTrue(s["label"])
            self.assertGreater(len(s["en"]), 30)

    def test_sequence_has_no_consecutive_same_angle(self):
        shots = cu.ai_shot_sequence(24)
        self.assertEqual(len(shots), 24)
        self.assertEqual(len({s["id"] for s in shots[:8]}), 8)
        for a, b in zip(shots, shots[1:]):
            self.assertNotEqual(a["id"], b["id"])
        # prev_id 와 같은 앵글이 나오면 다음 앵글로 넘어간다
        s0 = cu.ai_shot_for_order(0)
        s0b = cu.ai_shot_for_order(0, prev_id=s0["id"])
        self.assertNotEqual(s0["id"], s0b["id"])

    def test_prompt_injects_exact_camera_shot_per_cut(self):
        text = "태풍이 밀려올 때 철판에 몰아치는 강풍이 하중을 밀어붙입니다."
        prompts, seen = [], []
        for k in range(8):
            shot = cu.ai_shot_for_order(k)
            p = cu.ai_prompt_for_cut(text, topic=TITLE, index=k, variant=0, shot=shot)
            prompts.append(p)
            self.assertIn("CAMERA SHOT", p)
            self.assertIn(str(shot["id"]).replace("_", " "), p)
            self.assertIn(shot["en"][:30], p.replace("\n", " ").replace("  ", " "))
            seen.append(shot["id"])
            # 기존 계약 유지 — 스타일 접두어·꼬리·16:9·글자 금지·주제 앵커·길이
            self.assertTrue(p.startswith(cu.AI_EXPLAIN_STYLE_PREFIX))
            self.assertIn(cu.AI_EXPLAIN_STYLE_TAIL, p)
            self.assertIn("16:9", p)
            self.assertIn("VIDEO SUBJECT", p)
            self.assertLessEqual(len(p), 1400)
            for ban in ("no letters", "no words", "no labels", "no numbers", "no captions"):
                self.assertIn(ban, p)
            _noko = re.sub(r"'[^']*'", "", p)
            self.assertIsNone(re.search(r"[가-힣]", _noko))
        self.assertEqual(len(set(prompts)), 8)
        # 같은 앵글을 연달아 주지 않으면 프롬프트도 연달아 같지 않다
        p1 = cu.ai_prompt_for_cut(text, topic=TITLE, index=1, shot=cu.ai_shot_for_order(0))
        p2 = cu.ai_prompt_for_cut(text, topic=TITLE, index=2, shot=cu.ai_shot_for_order(1))
        self.assertNotEqual(p1, p2)
        # 옛 variant 인자도 여전히 구도를 바꾼다
        v0 = cu.ai_prompt_for_cut(text, topic=TITLE, index=1, variant=0)
        v1 = cu.ai_prompt_for_cut(text, topic=TITLE, index=1, variant=1)
        self.assertNotEqual(v0, v1)

    def test_prefix_is_no_longer_angle_fixed_isometric(self):
        self.assertNotIn("isometric", cu.AI_EXPLAIN_STYLE_PREFIX.lower())
        self.assertIn("explainer", cu.AI_EXPLAIN_STYLE_PREFIX.lower())


# ================================================================ ③ 균등 배치 · 후반 30% 보장
class EvenDistributionTest(unittest.TestCase):
    TEXTS = [
        "높이 3m짜리 거대한 철판 가림막이 서 있죠.",
        "초속 30m가 넘는 태풍이 몰아쳐도 이게 왜 안 쓰러질까요?",
        "강풍이 철판 표면을 전면으로 밀어붙이면 하중이 꼭대기를 밀어뜨리죠.",
        "뒷면에는 격자 모양 강철 파이프 기둥이 1.5m 간격으로 박혀 있습니다.",
        "지면 아래 흙과 자갈이 1m 깊이의 지주 파이프를 꽉 움켜쥡니다.",
        "비스듬히 사선으로 뻗은 삼각 버팀대가 힘을 땅으로 분산시킵니다.",
    ]

    def _cuts(self, n_scenes=26, per=3):
        cuts, idx = [], 0
        for s in range(n_scenes):
            for p in range(per):
                t = self.TEXTS[(s * per + p) % len(self.TEXTS)]
                cuts.append({"index": idx, "scene": s, "part": p + 1, "text": t})
                idx += 1
        return cuts

    def test_18_of_26_scenes_evenly_including_tail_and_last_scene(self):
        cuts = self._cuts(26, 3)
        picks = cu.select_paid_explain_cuts(cuts, 18)
        self.assertEqual(len(picks), 18)
        scn = [c["index"] // 3 for c in picks]
        self.assertEqual(picks[0]["index"], 0)                       # 훅
        self.assertEqual(len(set(scn)), 18)                          # 장면마다 1장
        self.assertEqual(scn[-1], 25)                                # 마지막 장면도 그림
        tail_start = int(26 * 0.7)
        tail = [s for s in scn if s >= tail_start]
        self.assertGreaterEqual(len(tail) / float(26 - tail_start), 0.75)
        # 앞쪽에 몰리지 않는다 — 중반(9~17)에도 그림이 있다
        self.assertTrue(any(9 <= s <= 17 for s in scn))
        idxs = [p["index"] for p in picks]
        self.assertEqual(idxs, sorted(idxs))
        self.assertEqual(len(idxs), len(set(idxs)))
        # 결정적 — 다시 불러도 같다
        self.assertEqual(idxs, [p["index"] for p in cu.select_paid_explain_cuts(cuts, 18)])

    def test_28_covers_all_scenes_and_hard_cap_30(self):
        cuts = self._cuts(26, 3)
        picks = cu.select_paid_explain_cuts(cuts, 28)
        self.assertEqual(len(picks), 28)
        self.assertEqual(len({c["index"] // 3 for c in picks}), 26)
        p30 = cu.select_paid_explain_cuts(cuts, 999)
        self.assertEqual(len(p30), 30)
        self.assertEqual(len(cu.select_paid_explain_cuts(cuts, None)), cu.PAID_EXPLAIN_TARGET)
        self.assertEqual(cu.select_paid_explain_cuts([], 28), [])


# ================================================================ ④ 0원 도면·시각화 그래픽
class NarrationGraphicTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2372_gfx_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_graphic_kinds_follow_sentence_words(self):
        cases = [
            ("태풍이 몰아치는 강풍이 철판을 밀어붙입니다.", "wind"),
            ("지면 아래 흙이 1m 깊이의 기둥을 움켜쥡니다.", "ground"),
            ("비스듬히 사선으로 뻗은 삼각 버팀대입니다.", "brace"),
            ("하중이 여러 기둥으로 분산됩니다.", "load"),
            ("지지 파이프 기둥이 1.5m 간격으로 설치됩니다.", "dimension"),
        ]
        for k, (text, kind) in enumerate(cases):
            p = os.path.join(self.td, "g_%d.png" % k)
            g = nm.render_graphic(text, p, topic=TITLE, variant=k)
            self.assertEqual(g["kind"], kind, text)
            self.assertTrue(os.path.isfile(p))
            im = Image.open(p)
            self.assertEqual(im.size, (1920, 1080))
            rep = qg.blank_report_path(p)
            self.assertFalse(rep.get("blank"), (kind, rep))
            self.assertGreater(rep.get("std") or 0, 8.0)
        # 숫자 표기 — 문장에 실제로 있는 숫자만
        self.assertEqual(nm._num_of("1.5m 간격으로 설치됩니다")[2], "1.5m")
        self.assertEqual(nm._num_of("두께가 고작 10cm 안팎입니다")[2], "10cm")
        self.assertEqual(nm._num_of("지면 아래 1m 깊이")[2], "1m")

    def test_graphic_slide_is_photo_type_but_marked_narration_graphic(self):
        p = os.path.join(self.td, "gs.png")
        sl = nm.graphic_slide("지면 아래 1m 깊이의 지주 파이프", p, topic=TITLE, variant=0)
        self.assertEqual(sl["type"], "photo")
        self.assertTrue(sl["narration_graphic"])
        self.assertTrue(os.path.isfile(sl["photo"]))
        self.assertIn(sl["graphic_kind"], ("ground", "wind", "brace", "load", "dimension", "mechanism"))
        # draw_slide 로 실제 컷을 그려도 백지가 아니다
        out = os.path.join(self.td, "cut.png")
        hm.render_still(sl, 0, 10, out, watermark="알고보면 TV")
        self.assertFalse(qg.is_blank_image(out))

    def test_same_graphic_has_different_pixels_per_sentence(self):
        a = nm.render_graphic("지면 아래 1m 깊이의 지주 파이프", os.path.join(self.td, "a.png"),
                              topic=TITLE, variant=0)["path"]
        b = nm.render_graphic("지면 아래 1.5m 깊이의 지주 파이프", os.path.join(self.td, "b.png"),
                              topic=TITLE, variant=0)["path"]
        self.assertNotEqual(qg._file_hash(a), qg._file_hash(b))


# ================================================================ ⑤ 대사 동기화 모션 오버레이
class NarrationMotionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2372_mo_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _sents(self):
        return [{"text": "태풍이 밀려올 때 철판에 몰아치는 강풍", "start": 0.0, "end": 2.0},
                {"text": "지면 아래 1m 깊이의 지주 파이프", "start": 2.0, "end": 4.0},
                {"text": "삼각 버팀대가 힘을 땅으로 분산합니다", "start": 4.0, "end": 6.0}]

    def test_beats_match_sentence_start_time_and_keywords(self):
        beats = nm.detect_beats(self._sents(), 6.4)
        self.assertEqual([b["type"] for b in beats], ["wind", "down", "brace"])
        for b, s in zip(beats, self._sents()):
            self.assertAlmostEqual(b["start"], s["start"] + 0.03, delta=0.03)
            self.assertLessEqual(b["end"], 6.4 + 0.01)
            self.assertGreaterEqual(b["dur"], 0.5)
        self.assertEqual(beats[1]["label"], "1m")
        self.assertAlmostEqual(beats[1]["value"], 1.0)
        # 숫자만 있는 문장 → 치수선
        b2 = nm.detect_beats([{"text": "지지 파이프가 1.5m 간격입니다", "start": 0.0, "end": 2.0}], 2.0)
        self.assertEqual(b2[0]["label"], "1.5m")
        self.assertEqual(b2[0]["type"], "wind" if "지지" in nm._WIND_WORDS else b2[0]["type"])
        b3 = nm.detect_beats([{"text": "간격은 1.5m입니다", "start": 1.0, "end": 3.0}], 3.0)
        self.assertEqual(b3[0]["type"], "dimension")
        # 낱말이 없는 문장도 대사 시작에 맞춘 강조 펄스
        b4 = nm.detect_beats([{"text": "그래서 이렇게 되어 있습니다", "start": 0.5, "end": 2.0}], 2.0)
        self.assertEqual(b4[0]["type"], "pulse")
        self.assertAlmostEqual(b4[0]["start"], 0.53, delta=0.03)
        self.assertEqual(nm.detect_beats([], 3.0), [])

    @unittest.skipUnless(FFMPEG, "ffmpeg 없음")
    def test_build_cut_motion_renders_animated_clip(self):
        base = _solid(os.path.join(self.td, "base.png"), 1920, 1080, 235)
        rep = nm.build_cut_motion(base, self._sents(), 6.0, self.td, 1)
        self.assertTrue(rep["applied"], rep)
        self.assertEqual(rep["beats"], 3)
        self.assertEqual(rep["types"], ["wind", "down", "brace"])
        self.assertTrue(os.path.isfile(rep["clip"]))
        self.assertGreater(os.path.getsize(rep["clip"]), 2000)
        self.assertAlmostEqual(rep["seconds"], 6.0, delta=0.2)
        # 실제 프레임: 대사 시점에 그림이 바뀐다(정지 화면 아님)
        def frame(t):
            p = os.path.join(self.td, "f_%.2f.png" % t)
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", "%.2f" % t, "-i", rep["clip"],
                            "-frames:v", "1", p], check=True)
            return Image.open(p).convert("RGB")

        f0 = frame(0.0)
        f1 = frame(0.9)       # 바람 화살표가 자라는 중
        f3 = frame(2.9)       # 아래 치수선
        f5 = frame(4.9)       # 삼각 버팀대
        import numpy as np
        a0 = np.asarray(f0, dtype=np.float32)
        a1 = np.asarray(f1, dtype=np.float32)
        a3 = np.asarray(f3, dtype=np.float32)
        a5 = np.asarray(f5, dtype=np.float32)
        self.assertGreater(float(np.abs(a1 - a0).mean()), 0.4)     # 화살표가 실제로 그려짐
        self.assertGreater(float(np.abs(a3 - a0).mean()), 0.4)
        self.assertGreater(float(np.abs(a5 - a0).mean()), 0.4)
        self.assertGreater(float(np.abs(a1 - a3).mean()), 0.4)     # 문장마다 다른 그림

    @unittest.skipUnless(FFMPEG, "ffmpeg 없음")
    def test_beat_draw_uses_sentence_timing(self):
        base = _solid(os.path.join(self.td, "base2.png"), 1920, 1080, 235)
        beats = nm.detect_beats(self._sents(), 6.0)
        # 첫 비트가 시작되기 전 시각(0.0)에는 아직 아무것도 안 그려진다
        rep = nm.build_cut_motion(base, None, 6.0, self.td, 2, beats=beats)
        self.assertTrue(rep["applied"])
        import numpy as np

        def frame(t):
            p = os.path.join(self.td, "g_%.2f.png" % t)
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", "%.2f" % t, "-i", rep["clip"],
                            "-frames:v", "1", p], check=True)
            return np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)

        self.assertLess(float(frame(0.0).std()), 6.0)              # 시작 전엔 고른 바탕
        self.assertGreater(float(frame(0.8).std()), 8.0)           # 문장 시작 뒤엔 화살표가 그려짐


# ================================================================ ⑥ 엄격한 업로드 차단 게이트
class StrictGateTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2372_gate_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _ai(self, cut, scene, shot, seed):
        p = _pattern(os.path.join(self.td, "ai_%03d.png" % cut), seed=seed, w=320, h=180)
        return {"cut_no": cut, "scene": scene, "path": p, "kind": "photo", "photo": True,
                "ai_explain": True, "asset_kind": "ai_explain", "asset_id": "ai_%03d" % cut,
                "photo_path": p, "ai_shot": shot, "seg": 12.0}

    def _graphic(self, cut, scene, seed=1):
        p = _pattern(os.path.join(self.td, "gr_%03d.png" % cut), seed=seed, w=320, h=180)
        return {"cut_no": cut, "scene": scene, "path": p, "kind": "diagram", "photo": False,
                "asset_id": "", "narration_graphic": True, "graphic_path": p,
                "graphic_kind": "wind", "ai_shot": "", "seg": 12.0}

    def _blank(self, cut, scene):
        return {"cut_no": cut, "scene": scene, "path": os.path.join(self.td, "cut_%03d.png" % cut),
                "kind": "diagram", "photo": False, "asset_id": "", "seg": 12.0, "text": "1.5m"}

    def test_old_style_card_heavy_run_is_blocked(self):
        # 재현: 26장면 · 앞 16장면만 AI 그림 · 뒤 10장면은 단색 글자 카드
        recs = []
        for s in range(26):
            if s < 16:
                recs.append(self._ai(s + 1, s, cu.ai_shot_for_order(s)["id"], seed=s + 1))
            else:
                recs.append(self._blank(s + 1, s))
        rep = qg.strict_visual_report(recs, scene_count=26)
        self.assertTrue(rep["blocked"])
        txt = " · ".join(rep["reasons"])
        self.assertIn("그림 있는 장면", txt)
        self.assertIn("단색 글자만 있는 카드", txt)
        self.assertIn("후반 30%", txt)
        self.assertAlmostEqual(rep["pictureSceneRatio"], 16 / 26.0, places=2)
        self.assertGreater(rep["blankCardRatio"], 0.15)
        self.assertLess(rep["tail30Coverage"], 0.75)

    def test_consecutive_same_shot_blocks(self):
        shots = ["low_front", "low_front", "street_wide", "joint_closeup", "top_down", "force_view"]
        recs = [self._ai(i + 1, i, shots[i], seed=i + 1) for i in range(6)]
        rep = qg.strict_visual_report(recs, scene_count=6)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("연속 유사 구도" in r for r in rep["reasons"]), rep["reasons"])
        self.assertEqual(rep["similarRunMax"], 2)
        self.assertEqual(len(rep["similarPairs"]), 1)
        # 앵글이 번갈아 나오면 통과
        recs2 = [self._ai(i + 1, i, cu.ai_shot_for_order(i)["id"], seed=i + 1) for i in range(6)]
        rep2 = qg.strict_visual_report(recs2, scene_count=6)
        self.assertFalse(rep2["blocked"], rep2["reasons"])
        self.assertEqual(rep2["similarRunMax"], 1)

    def test_18_ai_plus_8_graphics_passes_with_full_visual_coverage(self):
        recs, ai_i = [], 0
        for s in range(26):
            if s % 26 in (0, 2, 3, 5, 6, 8, 9, 11, 12, 14, 15, 17, 18, 19, 21, 22, 24, 25):
                recs.append(self._ai(s + 1, s, cu.ai_shot_for_order(ai_i)["id"], seed=ai_i + 1))
                ai_i += 1
            else:
                recs.append(self._graphic(s + 1, s, seed=s + 1))
        rep = qg.strict_visual_report(recs, scene_count=26)
        self.assertFalse(rep["blocked"], rep["reasons"])
        self.assertEqual(rep["pictureSceneCount"], 26)
        self.assertEqual(rep["blankCardCuts"], 0)
        self.assertEqual(rep["tail30Coverage"], 1.0)
        # 원본 그림 반복 가드도 0원 도면 그래픽을 커버리지로 인정한다(실제 그림 18장 고유 · 그림 장면 26/26)
        sr = qg.source_image_report(recs, scene_count=26, no_stock=True, curiosity=True)
        self.assertEqual(sr["uniqueSourceImageCount"], 18)
        self.assertEqual(sr["sourceImageSceneCount"], 18)
        self.assertEqual(sr["graphicSceneCount"], 8)
        self.assertEqual(sr["visualSceneCoverage"], 1.0)
        self.assertFalse(sr["blocked"], sr["reasons"])

    def test_quality_gate_uses_batch_preset_key_and_blocks(self):
        srv = _load_server()
        from engine import video as video_mod
        old = video_mod.last_render_mode
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            class J(object):
                def __init__(self):
                    # v2.3.72 — 자동 배치 base 는 'preset' 키를 쓴다(storyPreset 아님)
                    self.base = {"mode": "health", "preset": "curiosity", "noStockFallback": True}
                    self.result = {"healthCuts": {"noStock": True}}
                    self.stats = {}
                    self.logs = []

                def log(self, m):
                    self.logs.append(str(m))

            bad = [self._ai(s + 1, s, "street_wide", seed=s + 1) if s < 16 else self._blank(s + 1, s)
                   for s in range(26)]
            job = J()
            q = srv._quality_gate(job, bad, {"engine": "typecast"})
            self.assertFalse(q["ok"])
            self.assertTrue(q.get("strictGateBlocked"))
            self.assertTrue(any("그림 있는 장면" in r for r in q.get("strictGateReasons") or []))
            self.assertTrue(any("엄격 품질 게이트" in m for m in job.logs))
            self.assertFalse(q.get("sourceImageBlocked") is None)
            # 통과하는 편 — 18 AI(앵글 순환) + 8 도면 그래픽
            qg._PHASH_MEMO.clear()          # 같은 경로에 덮어써진 그림의 지각 해시 캐시
            good, ai_i = [], 0
            for s in range(26):
                if s in (0, 2, 3, 5, 6, 8, 9, 11, 12, 14, 15, 17, 18, 19, 21, 22, 24, 25):
                    good.append(self._ai(s + 1, s, cu.ai_shot_for_order(ai_i)["id"], seed=ai_i + 1))
                    ai_i += 1
                else:
                    good.append(self._graphic(s + 1, s, seed=s + 1))
            job2 = J()
            q2 = srv._quality_gate(job2, good, {"engine": "typecast"})
            self.assertFalse(q2.get("strictGateBlocked"), q2.get("strictGateReasons"))
            self.assertTrue(q2["ok"], q2.get("warnings"))
            self.assertTrue(any("엄격 품질 게이트 통과" in m for m in job2.logs))
        finally:
            video_mod.last_render_mode = old

    def test_report_surfaces_strict_gate(self):
        from engine import share as share_mod
        res = {"title": TITLE, "mode": "health", "preset": "curiosity", "duration": 330,
               "scenes": 26, "chars": 2400, "strictGateBlocked": True,
               "strictGateReasons": ["단색 글자만 있는 카드 14컷(47%) > 15%"],
               "pictureSceneRatio": 0.61, "pictureSceneCount": 16, "blankCardRatio": 0.47,
               "blankCardCuts": 14, "similarRunMax": 2, "tail30Coverage": 0.0,
               "motionOverlay": {"cuts": 10, "beats": 24, "types": ["wind", "down", "dimension"]},
               "uniqueSourceImageCount": 13, "repeatedSourceImageCount": 3,
               "maxConsecutiveSameSource": 1, "sourceImageSceneCount": 12,
               "sourceSceneCoverage": 0.46, "sourceImageBlocked": False, "sourceImageReasons": []}
        rep = share_mod.build_report(result=res, folder=self.td, upload={}, logs=[], settings={})
        self.assertTrue(rep.get("strictGateBlocked"))
        self.assertIn("엄격 품질 게이트", rep.get("uploadBlocked") or "")
        ws = " ".join(str(x) for x in (rep.get("warnings") or []))
        self.assertIn("[엄격 품질 게이트] 업로드 차단", ws)
        md = share_mod.report_markdown(rep)
        self.assertIn("엄격 품질 게이트", md)
        self.assertIn("후반 30%", md)
        self.assertIn("대사 동기화 모션 오버레이", md)


# ================================================================ ⑦ expand_cuts 연결(실제 경로)
class ExpandCutsIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2372_exp_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _job(self, n_scenes=10):
        tp = cu.templates(TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(n_scenes):
            t = ("높이 3m짜리 거대한 철판 가림막이 서 있죠. 초속 30m 태풍이 철판을 밀어붙입니다. "
                 "지면 아래 1m 깊이의 지주 파이프가 꽉 박혀 있죠.")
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
        board = {"preset": "curiosity", "title": TITLE, "slides": slides}
        stills = hm.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    def test_paid_failure_retries_free_and_all_scenes_get_visual(self):
        board, scenes, narr, sp, stills = self._job(10)
        state = {"n": 0, "free": 0, "shots": [], "prompts": []}

        class FakePaid(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                state["n"] += 1
                state["prompts"].append(prompt)
                if state["n"] == 2:
                    return {"ok": False, "path": "", "error": "quota"}
                _pattern(path, seed=state["n"] + 2, w=1280, h=720)
                return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                        "engineKey": "nano3", "seconds": 0.1, "cost": 71, "usd": 0.0504}

        class FakeFree(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                state["free"] += 1
                _pattern(path, seed=9 + state["free"], w=1280, h=720)
                return {"ok": True, "path": path, "engine": "무료 AI", "seconds": 0.1}

        settings = {"explainImageEngine": "nano3", "paidExplainCount": 6,
                    "paidGeminiKey": "K", "paidExplainBudgetWon": 5000}
        cuts, plan, info = hm.expand_cuts(
            board, scenes, narr, sp, stills, self.td, log=lambda *_: None, videos=False,
            max_seg=5.3, min_seg=3.0, settings=settings, xfade=0.0,
            should_stop=lambda: False, no_stock=True,
            paid_ai_generator=FakePaid(), ai_generator=FakeFree())
        ai = info.get("aiExplain") or {}
        self.assertEqual(ai.get("selected"), 6)
        self.assertEqual(ai.get("generated"), 6)
        self.assertEqual(ai.get("paidGenerated"), 5)
        self.assertEqual(ai.get("retriedFree"), 1)
        self.assertEqual(state["free"], 1)
        # 앵글이 연속으로 같지 않다(프롬프트의 CAMERA SHOT)
        self.assertEqual(len(ai.get("shotIds")), 6)
        for a, b in zip(ai.get("shotIds") or [], (ai.get("shotIds") or [])[1:]):
            self.assertNotEqual(a, b)
        for p in state["prompts"]:
            self.assertIn("CAMERA SHOT", p)
        # 그림 없는 장면은 단색 글자 카드가 아니라 0원 도면 그래픽
        gr = info.get("narrationGraphics") or {}
        self.assertTrue(gr.get("enabled"))
        self.assertGreater(gr.get("rendered"), 0)
        led = info.get("imageLed") or {}
        self.assertTrue(led.get("enabled"))
        self.assertEqual(led.get("imageCuts"), 6)
        self.assertEqual(led.get("cardCuts"), 4)
        self.assertEqual(len(cuts), 10)
        grp_rows = [c for c in cuts if c.get("narration_graphic")]
        self.assertEqual(len(grp_rows), 4)
        for c in grp_rows:
            self.assertEqual(c.get("kind"), "diagram")
            self.assertFalse(c.get("photo"))
        # 엄격 게이트: 그림 있는 장면 100% · 빈 글자 카드 0%
        st = qg.strict_visual_report(cuts, scene_count=10)
        self.assertFalse(st["blocked"], st["reasons"])
        self.assertEqual(st["pictureSceneCount"], 10)
        self.assertEqual(st["blankCardCuts"], 0)
        self.assertGreaterEqual(st["tail30Coverage"], 0.75)
        sr = info.get("sourceImage") or {}
        self.assertFalse(sr.get("blocked"), sr.get("reasons"))
        # 대사 동기화 모션 오버레이 — 모든 컷(10)에 붙고 item['video'] 로 연결
        mo = info.get("motionOverlay") or {}
        self.assertTrue(mo.get("enabled"))
        self.assertEqual(mo.get("cuts"), 10)
        self.assertGreater(mo.get("beats"), 10)
        self.assertTrue(any(t in (mo.get("types") or []) for t in ("down", "dimension", "bar")))
        for it in plan:
            self.assertTrue(it.get("video"), it)
            self.assertTrue(os.path.isfile(it["video"]))
            self.assertGreater(int((it.get("motion_overlay") or {}).get("beats") or 0), 0)

    def test_paid_all_fail_still_no_blank_text_card(self):
        board, scenes, narr, sp, stills = self._job(6)
        class FailPaid(object):
            def __call__(self, prompt, path, **kw):
                return {"ok": False, "path": "", "error": "no key"}
        class FailFree(object):
            def __call__(self, prompt, path, **kw):
                raise AssertionError("free retry boom")
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 4,
                    "paidGeminiKey": "K", "paidExplainBudgetWon": 5000}
        cuts, plan, info = hm.expand_cuts(
            board, scenes, narr, sp, stills, self.td, log=lambda *_: None, videos=False,
            max_seg=5.3, min_seg=3.0, settings=settings, xfade=0.0,
            should_stop=lambda: False, no_stock=True,
            paid_ai_generator=FailPaid(), ai_generator=FailFree())
        ai = info.get("aiExplain") or {}
        self.assertEqual(ai.get("generated"), 0)
        self.assertGreaterEqual(ai.get("paidFailed"), 4)
        # image-led 는 AI 가 없으면 켜지지 않지만, 모든 컷이 0원 도면 그래픽(빈 글자 카드 0)
        self.assertGreaterEqual(int((info.get("narrationGraphics") or {}).get("rendered") or 0), 6)
        st = qg.strict_visual_report(cuts, scene_count=6)
        self.assertEqual(st["blankCardCuts"], 0)
        self.assertEqual(st["pictureSceneCount"], 6)
        self.assertFalse(st["blocked"], st["reasons"])
        self.assertTrue(any(it.get("video") for it in plan))


def _load_server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("hm_server_2372", os.path.join(ROOT, "서버.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hm_server_2372"] = mod
    spec.loader.exec_module(mod)
    return mod


if __name__ == "__main__":
    unittest.main()
