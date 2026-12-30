# -*- coding: utf-8 -*-
"""v2.3.74 — 🎯 쇼츠→본편 유입 엔딩 훅 + CTR 썸네일 공식 + 다중 반전·머니체크 카드 + 대본 90% 살리기.

    python -m unittest tests.test_v2374 -v

검증 핵심
· shorts_hook — 엔딩 내레이션 1줄·CTA 배지·8단계 바운스 화살표 레이어(안전 영역 · 겹침 0) ·
  cliffhanger(반전 앞 끊기 · 문장 경계 · 길이 증가 0) · build_sequence · hook_guide/with_hook_guide.
· make_card_shorts hook_seq/card_hook_seq — 길이 증가 0 · 훅 창에만 골드 배지 · 인자 없으면 기존과 동일.
· 쇼츠 설명란·고정댓글 초안 → 업로드 직후 commentThreads.insert 첫 댓글 자동 등록 + 실패 폴백(초안 보존).
· CTR 썸네일 공식 — 3~5단어 압축 카피 · Pretendard ExtraBold · 노란/흰색 고대비 · 두꺼운 외곽선.
· 알고보면 TV 다중 반전(1→2→3번 · 진짜 이유는 후반) · 머니체크 숫자·체크리스트 카드 강화.
· 긴급 수리 — 대본 최소 글자 수 90% 이상 살리기(보강 1회) · 설계도 7분·대본 15분 전체 시간 상한(v2.3.79에서 대본 30분으로 상향).
· 버전 2.3.74 · 이전 기능 유지.
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image                          # noqa: E402

from engine import auto as auto_mod            # noqa: E402
from engine import cutaway_anim as ca          # noqa: E402
from engine import curiosity as cu             # noqa: E402
from engine import formats as fmts             # noqa: E402
from engine import health as health_mod        # noqa: E402
from engine import monetization as mon         # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import shorts as shorts_mod        # noqa: E402
from engine import shorts_hook as sh           # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import util                        # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)
HOOK_LINE = "진짜 이유는 아래 본편에서"
CTA = "↓ 전체 원리는 아래 관련 동영상"


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2374", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _probe(path):
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,nb_frames:format=duration,size",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


# ================================================================ ① 상수·설정
class HookFlowConfigTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(sh.HOOK_LINE, HOOK_LINE)
        self.assertEqual(sh.CTA_TEXT, CTA)
        self.assertEqual(sh.PHASES, 8)
        self.assertEqual(sh.SEQ_FPS, 8)
        self.assertEqual(sh.HOOK_SEC, 2.5)
        self.assertLessEqual(sh.HOOK_SEC_MIN, sh.HOOK_SEC)
        self.assertLessEqual(sh.HOOK_SEC, sh.HOOK_SEC_MAX)

    def test_enabled_and_sec(self):
        self.assertTrue(sh.enabled(None))
        self.assertTrue(sh.enabled({}))
        self.assertTrue(sh.enabled({}, {}))
        self.assertFalse(sh.enabled({"shortsHook": False}))
        self.assertFalse(sh.enabled({}, {"endingHook": False}))
        self.assertTrue(sh.enabled({"shortsHook": False}, {"endingHook": True}))
        self.assertEqual(sh.hook_sec({}), 2.5)
        self.assertEqual(sh.hook_sec({"shortsHookSec": 2.0}), 2.0)
        self.assertEqual(sh.hook_sec({"shortsHookSec": 9}), 2.5)       # 상한
        self.assertEqual(sh.hook_sec({"shortsHookSec": 0.2}), 2.0)     # 하한
        self.assertEqual(sh.hook_sec({"shortsHookSec": "nan?"}), 2.5)

    def test_guide_and_comment_drafts(self):
        g = sh.hook_guide("https://youtu.be/ABC", "본편 제목")
        self.assertIn(HOOK_LINE, g)
        self.assertIn("https://youtu.be/ABC", g)
        c = sh.pinned_comment_draft("", "제목")
        self.assertIn(HOOK_LINE, c)
        self.assertEqual(c.count("\n"), 0)                              # 1줄 초안
        self.assertIn("{MAIN_VIDEO_URL}", c)
        c2 = sh.pinned_comment_draft("https://youtu.be/ABC")
        self.assertIn("https://youtu.be/ABC", c2)
        fc = sh.first_comment("https://youtu.be/ABC")
        self.assertIn(HOOK_LINE, fc)
        self.assertIn("https://youtu.be/ABC", fc)
        self.assertIn(HOOK_LINE, sh.first_comment(""))

    def test_with_hook_guide_keeps_first_and_disclosure(self):
        dis = "※ AI 합성 표시"
        d = sh.with_hook_guide("커스텀 설명\n\n" + dis, main_url="https://youtu.be/X",
                               ai_disclosure=dis)
        self.assertTrue(d.startswith("커스텀 설명"))
        self.assertTrue(d.endswith(dis))
        self.assertIn(HOOK_LINE, d)
        # 이미 있으면 그대로
        once = sh.with_hook_guide(d, main_url="https://youtu.be/X", ai_disclosure=dis)
        self.assertEqual(once, d)
        self.assertEqual(sh.with_hook_guide("", "https://youtu.be/X").split("\n")[0][:12],
                         HOOK_LINE[:12])

    def test_hook_window_never_exceeds_total(self):
        s, e = sh.hook_window(10.0)
        self.assertAlmostEqual(s, 7.5)
        self.assertAlmostEqual(e, 10.0)
        s2, e2 = sh.hook_window(1.0)
        self.assertAlmostEqual(s2, 0.0)
        self.assertAlmostEqual(e2, 1.0)


# ================================================================ ② 오버레이 레이어
class HookLayerTest(unittest.TestCase):
    def test_layers_all_kinds_geometry(self):
        for kind in ("health", "card", "cutaway"):
            lay = sh.LAYOUTS[kind]
            img, info = sh.make_layer(kind, phase=0)
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (lay["w"], lay["h"]))
            hb, cb, ab = info["hookBox"], info["ctaBox"], info["arrowBox"]
            self.assertTrue(hb and cb and ab, kind)
            for box in (hb, cb, ab):
                self.assertGreaterEqual(box[0], lay["left"] - 1, kind)
                self.assertLessEqual(box[2], lay["right"] + 1, kind)
                self.assertLessEqual(box[3], lay["h"], kind)
            self.assertLessEqual(hb[3], cb[1])          # 훅 칩이 CTA 배지 위
            self.assertEqual(info["line"], HOOK_LINE)
            self.assertEqual(info["ctaText"], CTA)
            # 실제로 픽셀이 그려졌다(빈 레이어 아님) — 골드 배지 픽셀 존재
            gold = sum(1 for x in range(cb[0], cb[2], 3) for y in range(cb[1], cb[3], 3)
                       if img.getpixel((x, y))[0] > 230 and img.getpixel((x, y))[1] > 190
                       and img.getpixel((x, y))[2] < 120 and img.getpixel((x, y))[3] > 200)
            self.assertGreater(gold, 40, kind)

    def test_health_layer_sits_below_subtitle_box(self):
        """v2.3.77 — 훅은 자막 박스 아래 + 유튜브 쇼츠 UI(화면 위 65%) 위(62% = 1190px)에서 끝난다."""
        from engine import shorts as shorts_mod, shorts_safe
        info = sh.make_layer("health", 0)[1]
        sub_bottom = shorts_mod.vertical_safe_zone(720, 1280)["subBottom"] * 1.5   # 653 × 1.5 = 980
        self.assertGreaterEqual(info["hookBox"][1], int(round(sub_bottom)))
        self.assertLessEqual(info["ctaBox"][3], shorts_safe.safe_bottom(1920))
        # cutaway 는 자막 캡슐 2줄 위끝(SUB_BOTTOM 1190 - 122 = 1068) 위 · UI 안전선 위
        ci = sh.make_layer("cutaway", 0)[1]
        self.assertLessEqual(ci["ctaBox"][3], int(ca.SUB_BOTTOM - 122))
        self.assertLessEqual(ci["ctaBox"][3], shorts_safe.safe_bottom(1920))

    def test_arrow_bounces_and_glow_cycles(self):
        dys = [sh.bounce_dy(k, 12) for k in range(8)]
        self.assertEqual(len(set(dys)), 5)              # 0 → 12 → 0 대칭
        self.assertEqual(dys[0], 0)
        self.assertEqual(dys[4], 12)
        ab = [sh.make_layer("health", k)[1]["arrowBox"][1] for k in range(8)]
        self.assertLess(min(ab), max(ab))               # 위아래로 움직인다
        imgs = [sh.make_layer("health", k)[0].tobytes() for k in range(8)]
        self.assertGreater(len(set(imgs)), 4)

    def test_build_sequence_files(self):
        td = tempfile.mkdtemp(prefix="hm2374_seq_")
        self.addCleanup(shutil.rmtree, td, True)
        seq = sh.build_sequence(td, "card")
        self.assertEqual(seq["count"], 8)
        self.assertEqual(seq["fps"], 8)
        self.assertEqual(len(seq["files"]), 8)
        for i in range(8):
            self.assertTrue(os.path.isfile(os.path.join(td, "hook_%02d.png" % i)))
        self.assertEqual(seq["pattern"], os.path.join(td, "hook_%02d.png"))
        self.assertEqual(seq["line"], HOOK_LINE)
        self.assertEqual(seq["ctaText"], CTA)

    def test_composite_adds_layer_only_when_called(self):
        fr = Image.new("RGB", (1080, 1920), (120, 140, 160))
        layers = [sh.make_layer("cutaway", k)[0] for k in range(8)]
        out = sh.composite(fr, layers, 0.25, fps=8)
        self.assertNotEqual(out.tobytes(), fr.tobytes())
        # 레이어 없으면 원본 그대로
        self.assertEqual(sh.composite(fr, [], 0.25).tobytes(), fr.tobytes())


# ================================================================ ③ 반전 앞 끊기
class CliffhangerTest(unittest.TestCase):
    def _plan(self, n=4, dur=10.0):
        return [{"duration": dur} for _ in range(n)]

    def test_cuts_before_strong_reveal(self):
        # 한 장면 20초 · 다들 믿는 통념 두 문장 뒤에 "그런데 진짜 이유는…" 반전 문장이 오는 대본
        scenes = [{"text": ("다들 엘리베이터가 와이어로만 버틴다고 굳게 믿고 있지만 그건 절반만 맞는 이야기입니다. "
                            "그래서 와이어가 끊어지면 그대로 추락한다고들 모두가 그렇게 말하고 있습니다. "
                            "그런데 진짜 이유는 바로 이 장치입니다. "
                            "조속기가 과속을 감지하면 레일을 움켜줍니다.")}]
        plan = [{"duration": 30.0}]
        dur, info = sh.cliffhanger(plan, scenes, 0.0, 30.0, xfade=0.0)
        self.assertTrue(info["trimmed"])
        self.assertTrue(info["beforeReveal"])
        self.assertLessEqual(dur, 30.0)                  # 절대 늘리지 않는다
        self.assertGreaterEqual(dur, 18.0)               # 60% 이상 유지
        self.assertIn("그런데", info["revealText"])

    def test_no_trim_when_reveal_is_early_or_weak(self):
        scenes = [{"text": "그런데 이건 첫 문장입니다. 그리고 다시 두 번째 문장입니다. "
                           "세 번째 문장은 평범합니다. 네 번째 문장도 평범합니다."}
                  for _ in range(4)]
        plan = self._plan(4, 10.0)
        dur, info = sh.cliffhanger(plan, scenes, 0.0, 20.0, xfade=0.8)
        self.assertLessEqual(dur, 20.0)
        if info["trimmed"]:
            # 반전이 앞쪽(0~40%)에만 있으면 반전 앞 컷은 안 한다
            self.assertFalse(info["beforeReveal"])

    def test_sentence_boundary_trim_small(self):
        # 문장이 10초 경계에서 중간에 잘리는 데이터: 장면 하나 10초에 문장 2개(각 5초)
        scenes = [{"text": "첫 번째 문장은 여기서 끝이 납니다. 두 번째 문장은 길게 이어집니다."},
                  {"text": "세 번째 문장은 여기서 끝이 납니다. 네 번째 문장은 길게 이어집니다."}]
        plan = self._plan(2, 10.0)
        # 0.8초 페이드 가정 오프셋: 2번 장면 시작 = 9.2, 두 번째 문장 시작 ≈ 14.2 → window 0..16.6
        dur, info = sh.cliffhanger(plan, scenes, 0.0, 16.6, xfade=0.8)
        self.assertLessEqual(dur, 16.6)
        if info["trimmed"]:
            self.assertLessEqual(info["cutSec"], 2.5)
            self.assertGreaterEqual(dur, 16.6 * 0.6)

    def test_empty_input_safe(self):
        self.assertEqual(sh.cliffhanger([], [], 0, 10)[0], 10.0)
        self.assertEqual(sh.cliffhanger(None, None, 0, 0)[0], 0.0)

    def test_reshorts_caption_test_data_not_broken(self):
        """test_v2348 데이터(장면 3개 × 10초 · 28초 창)에서 트림이 없거나 60% 이상 유지."""
        plan = [{"duration": 10.0} for _ in range(3)]
        txt = "가나다라마바사아자차카타파하 " * 4 + "끝났습니다."
        scenes = [{"text": txt} for _ in range(3)]
        dur, info = sh.cliffhanger(plan, scenes, 0.0, 28.0, xfade=0.8)
        self.assertLessEqual(dur, 28.0)
        self.assertGreaterEqual(dur, 28.0 * 0.6)


# ================================================================ ④ make_card_shorts 훅 합성
class VideoHookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.mkdtemp(prefix="hm2374_vid_")
        cls.src = os.path.join(cls.td, "src.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=0x9CCBEA:size=1280x720:rate=25:duration=6",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=6",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", cls.src], check=True)
        cls.frame = shorts_mod.make_health_frame(
            os.path.join(cls.td, "frame.png"), title="15층 엘리베이터 테스트 제목",
            subtitle="자막 한 줄 테스트.", badge="알고보면")
        cls.card = shorts_mod.make_card(os.path.join(cls.td, "card.png"), "15층 엘리베이터",
                                        line1=shorts_mod.END_LINE_FIXED, line2="본편 전체 보기")
        cls.bseq = sh.build_sequence(os.path.join(cls.td, "bh"), "health")
        cls.cseq = sh.build_sequence(os.path.join(cls.td, "ch"), "card")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.td, ignore_errors=True)

    def _frame_at(self, mp4, t, name):
        p = os.path.join(self.td, name)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", "%.2f" % t, "-i", mp4,
                        "-frames:v", "1", p], check=True)
        return Image.open(p).convert("RGB")

    def test_hook_render_same_duration_and_window(self):
        dst = os.path.join(self.td, "short_hook.mp4")
        video_mod.make_card_shorts(self.src, dst, FFMPEG, 0.0, 4.0, frame=self.frame,
                                   end_card=self.card, end_sec=4.0,
                                   hook_seq=self.bseq, hook_sec=2.5,
                                   card_hook_seq=self.cseq, card_hook_sec=2.5)
        info = _probe(dst)
        self.assertAlmostEqual(float(info["format"]["duration"]), 8.0, delta=0.2)  # 길이 증가 0
        v = [s for s in info["streams"] if s.get("codec_type") == "video"][0]
        self.assertEqual((int(v["width"]), int(v["height"])), (1080, 1920))
        # 몸통(0~4초) 훅 창은 1.5~4.0초 · 1.0초는 훅 전(배지 없음) · 3.0초는 훅(배지 있음)
        f_early = self._frame_at(dst, 1.0, "h_early.png")
        f_hook = self._frame_at(dst, 3.0, "h_hook.png")
        f_card_no = self._frame_at(dst, 4.8, "h_card_no.png")
        f_card_hook = self._frame_at(dst, 6.8, "h_card_hook.png")
        # v2.3.77 — CTA 배지 위치는 shorts_hook LAYOUTS 를 그대로 따라간다(유튜브 쇼츠 UI 위)
        hb_box = tuple(self.bseq["ctaBox"])
        cb_box = tuple(self.cseq["ctaBox"])
        _hx, _hy = (hb_box[0] + hb_box[2]) // 2, (hb_box[1] + hb_box[3]) // 2
        e_px = f_early.getpixel((_hx, _hy))
        h_px = f_hook.getpixel((_hx, _hy))
        self.assertNotEqual(e_px, h_px)
        self.assertLess(h_px[2], 140)                   # 배지(노랑 + 짙은 글씨) → 파랑 아님

        def _yellowish(im, box):
            n = 0
            for x in range(box[0], box[2], 4):
                for y in range(box[1], box[3], 4):
                    r, g, b = im.getpixel((x, y))
                    if r > 220 and g > 180 and b < 130:
                        n += 1
            return n

        self.assertLess(_yellowish(f_early, hb_box), 20)
        self.assertGreater(_yellowish(f_hook, hb_box), 60)
        # 끝카드(4~8초) 훅 창은 5.5~8.0초
        self.assertLess(_yellowish(f_card_no, cb_box), 20)
        self.assertGreater(_yellowish(f_card_hook, cb_box), 60)
        from engine import shorts_safe
        self.assertLessEqual(hb_box[3], shorts_safe.safe_bottom(1920))
        self.assertLessEqual(cb_box[3], shorts_safe.safe_bottom(1920))

    def test_default_call_unchanged_no_hook(self):
        dst = os.path.join(self.td, "short_plain.mp4")
        video_mod.make_card_shorts(self.src, dst, FFMPEG, 0.0, 4.0, frame=self.frame,
                                   end_card=self.card, end_sec=4.0)
        f = self._frame_at(dst, 3.0, "plain.png")
        hb_box = tuple(self.bseq["ctaBox"])
        px = f.getpixel(((hb_box[0] + hb_box[2]) // 2, (hb_box[1] + hb_box[3]) // 2))
        self.assertGreater(px[2], 140)                  # 배지 없음(배경 파랑 그대로)


# ================================================================ ⑤ 서버 배선
class ServerWiringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = _read("서버.py")

    def test_health_shorts_hook_block(self):
        s = self.src
        for key in ("shorts_hook_mod.enabled", "shorts_hook_mod.hook_sec",
                    "shorts_hook_mod.cliffhanger", "shorts_hook_mod.build_sequence",
                    "hook_seq=hk_body", "card_hook_seq=hk_card", "card_hook_sec=",
                    "\"shortsHook\": shorts_info.get(\"hook\")", "쇼츠 엔딩 훅"):
            self.assertIn(key, s, key)

    def test_meta_comment_draft_and_ctr(self):
        s = self.src
        for key in ("쇼츠 고정댓글 초안 (본편 링크 유도", "쇼츠_고정댓글_초안.txt",
                    "shortsPinnedComment", "shortsHookLine",
                    "thumb_mod.compact_ctr_lines", "shorts_hook_mod.pinned_comment_draft",
                    "shorts_hook_mod.HOOK_LINE"):
            self.assertIn(key, s, key)

    def test_script_salvage_wired(self):
        s = self.src
        for key in ("script_mod.script_shortfall", "script_mod.augment_short_script",
                    "script_mod.SALVAGE_RATIO", "min_ratio=script_mod.SALVAGE_RATIO",
                    "multi_twist_report"):
            self.assertIn(key, s, key)

    def test_cutaway_comment_fn_wired(self):
        self.assertIn("comment_fn=_comment_fn", self.src)
        self.assertIn("yt_mod.post_comment(video_id, text, token=token)", self.src)

    def test_version_bumped(self):
        # v2.3.75 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        self.assertGreaterEqual(tuple(int(x) for x in version_mod.VERSION.split(".")), (2, 3, 74))
        rd = _read("README_사용법.md")
        self.assertTrue(rd.startswith("# 영상공장 v" + version_mod.VERSION))
        self.assertIn("v2.3.74 (2026-12-29)", rd)
        self.assertIn("## v2.3.74 자세히", rd)


# ================================================================ ⑥ 설명란·고정댓글·첫 댓글 자동 등록
class CommentAutoPostTest(unittest.TestCase):
    def test_shorts_funnel_and_description(self):
        sf = mon.shorts_funnel("", "15층 엘리베이터")
        self.assertEqual(sf["endLine"], mon.SHORTS_END_LINE)
        self.assertEqual(sf["hookLine"], HOOK_LINE)
        self.assertIn(HOOK_LINE, sf["description"])
        self.assertIn(mon.SHORTS_END_LINE, sf["description"])
        self.assertIn("본편 전체 보기", sf["description"])
        self.assertIn(HOOK_LINE, sf["comment"])
        self.assertIn(mon.MAIN_URL_PLACEHOLDER, sf["comment"])
        sd = auto_mod.shorts_description({"hashtags": ["#엘리베이터"]}, "https://youtu.be/M",
                                         "15층 엘리베이터")
        self.assertTrue(sd.startswith("본편에서 이어집니다"))
        self.assertIn(HOOK_LINE, sd)
        self.assertIn("https://youtu.be/M", sd)
        self.assertIn("#Shorts", sd)
        self.assertIn(auto_mod.AI_NOTICE, sd)

    def _make_result(self, td):
        video = os.path.join(td, "본편.mp4")
        shorts = os.path.join(td, "쇼츠_예고편.mp4")
        for p in (video, shorts):
            with open(p, "wb") as f:
                f.write(b"0" * 1024)
        return {"folder": td, "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
                "title": "15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?",
                "titles": ["15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?"],
                "description": "설명", "tags": ["엘리베이터"], "hashtags": ["#엘리베이터"],
                "mode": "health", "preset": "curiosity", "channelName": "알고보면 TV",
                "pinnedComment": "저장용 5줄 체크표\n\n질문 한 줄"}

    def test_upload_posts_first_comments_automatically(self):
        td = tempfile.mkdtemp(prefix="hm2374_up_")
        self.addCleanup(shutil.rmtree, td, True)
        res = self._make_result(td)
        posted = []

        def uploader(path, title, desc, **kw):
            vid = "MAIN0000001" if "본편" in path else "SHORT000001"
            return {"videoId": vid, "url": "https://youtu.be/" + vid, "privacy": "unlisted"}

        def commenter(vid, text, token=None, log=None):
            posted.append((vid, text))
            return {"commentId": "C_" + vid, "posted": True, "pinned": False}

        out = auto_mod.upload_episode(res, action="unlisted", log=lambda *a: None,
                                      uploader=uploader, commenter=commenter, comment=True)
        self.assertEqual(out["status"], "done")
        vids = [v for v, _ in posted]
        self.assertEqual(vids, ["MAIN0000001", "SHORT000001"])   # 본편 + 쇼츠 둘 다
        main_txt = posted[0][1]
        short_txt = posted[1][1]
        self.assertIn("저장용 5줄 체크표", main_txt)
        self.assertIn(HOOK_LINE, short_txt)                      # 쇼츠 첫 댓글 = 엔딩 훅 + 본편 링크
        self.assertIn("https://youtu.be/MAIN0000001", short_txt)
        self.assertIn(mon.SHORTS_END_LINE, short_txt)
        self.assertTrue(out["shorts"]["comment"].get("posted"))

    def test_comment_failure_keeps_upload_and_draft(self):
        td = tempfile.mkdtemp(prefix="hm2374_upf_")
        self.addCleanup(shutil.rmtree, td, True)
        res = self._make_result(td)
        logs = []

        def uploader(path, title, desc, **kw):
            vid = "MAIN0000002" if "본편" in path else "SHORT000002"
            return {"videoId": vid, "url": "https://youtu.be/" + vid, "privacy": "unlisted"}

        def bad_commenter(vid, text, token=None, log=None):
            raise RuntimeError("댓글 자동 작성 권한(youtube.force-ssl)이 없습니다")

        out = auto_mod.upload_episode(res, action="unlisted", log=logs.append,
                                      uploader=uploader, commenter=bad_commenter, comment=True)
        self.assertEqual(out["status"], "done")                  # 업로드 전체는 살아 있다
        self.assertIn("error", out["comment"])
        self.assertIn("error", out["shorts"]["comment"])
        # 초안 파일 보존 + 경고 로그
        d_main = os.path.join(td, "본편_고정댓글_초안.txt")
        d_short = os.path.join(td, "쇼츠_고정댓글_초안.txt")
        self.assertTrue(os.path.isfile(d_main))
        self.assertTrue(os.path.isfile(d_short))
        self.assertIn(HOOK_LINE, io.open(d_short, encoding="utf-8").read())
        joined = "\n".join(str(x) for x in logs)
        self.assertIn("⚠", joined)
        self.assertIn("초안", joined)

    def test_cutaway_comment_posted_and_fallback(self):
        """cutaway run — comment_fn 성공 시 첫 댓글 등록 · 실패 시 업로드 유지 + 초안 파일."""
        td = tempfile.mkdtemp(prefix="hm2374_cut_")
        self.addCleanup(shutil.rmtree, td, True)
        sc = ca.get_scene("elevator_safety_drop")
        tl = ca.build_timeline(sc).scaled(0.07)      # 0.84초 (빠른 시험)

        def fake_synth(text, out, voice):
            import wave
            import numpy as np
            n = 4800
            pcm = (0.1 * np.sin(np.arange(n) * 0.05) * 32767).astype(np.int16)
            with wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(48000)
                w.writeframes(pcm.tobytes())
            return out

        def upload_fn(path, title, desc, tags, privacy, publish_at, token, log):
            return {"videoId": "CUTVID00001", "url": "https://youtu.be/CUTVID00001",
                    "privacy": privacy}

        cmd = {"id": "t-2374-c1", "kind": "cutaway_shorts", "scene": "elevator_safety_drop",
               "title": "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts",
               "upload": True, "privacy": "unlisted", "mainUrl": "https://youtu.be/MAINX"}
        got = []

        def comment_fn(vid, text, token):
            got.append((vid, text))
            return {"commentId": "CC1", "posted": True, "pinned": False}

        res = ca.run(cmd, settings={}, base=td, status_fn=lambda m, c: {"connected": True, "state": "ok"},
                     token_reader=lambda m, c: {"channel": {"id": "UCDzu0AlMNMF4VlOR70bCafA",
                                                            "title": "알고보면 TV"}},
                     token_fn=lambda m, c: "TOK", upload_fn=upload_fn, synth_fn=fake_synth,
                     publish_preview=False, timeline=tl, render=True,
                     render_opts={"crf": "32", "preset": "ultrafast"}, comment_fn=comment_fn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(got[0][0], "CUTVID00001")
        self.assertIn(HOOK_LINE, got[0][1])
        self.assertIn("https://youtu.be/MAINX", got[0][1])
        rep = res["report"]
        self.assertTrue(rep["endingHook"]["enabled"])
        self.assertEqual(rep["endingHook"]["sec"], 2.5)
        self.assertIn(HOOK_LINE, rep["description"])
        self.assertTrue(rep["description"].endswith(ca.AI_DISCLOSURE))
        self.assertTrue(rep["upload"]["comment"].get("posted"))

        # 실패 폴백 — 앞서 만든 mp4 를 새 id 폴더에 복사해 render 없이 업로드→댓글 실패만 시험
        _src_mp4 = ""
        for _r, _d, _fs in os.walk(td):
            if ca.MP4_NAME in _fs:
                _src_mp4 = os.path.join(_r, ca.MP4_NAME)
                break
        self.assertTrue(_src_mp4)
        _dest2 = os.path.join(td, ca.OUT_SUBDIR, "t-2374-c2")
        os.makedirs(_dest2, exist_ok=True)
        shutil.copyfile(_src_mp4, os.path.join(_dest2, ca.MP4_NAME))
        logs = []

        def bad_comment(vid, text, token):
            raise RuntimeError("403 forbidden scope")

        cmd2 = dict(cmd, id="t-2374-c2")
        res2 = ca.run(cmd2, settings={}, base=td,
                      status_fn=lambda m, c: {"connected": True, "state": "ok"},
                      token_reader=lambda m, c: {"channel": {"id": "UCDzu0AlMNMF4VlOR70bCafA",
                                                             "title": "알고보면 TV"}},
                      token_fn=lambda m, c: "TOK", upload_fn=upload_fn, synth_fn=fake_synth,
                      publish_preview=False, timeline=tl, render=False,
                      comment_fn=bad_comment, log=logs.append)
        self.assertTrue(res2["ok"], res2)
        self.assertEqual(res2["report"]["upload"]["status"], "done")
        _cm = res2["report"]["upload"]["comment"]
        self.assertIn("error", _cm)
        _draft = _cm.get("draftFile") or ""
        self.assertTrue(_draft and os.path.isfile(_draft))
        self.assertIn(HOOK_LINE, io.open(_draft, encoding="utf-8").read())
        self.assertIn("⚠", "\n".join(str(x) for x in logs))

    def test_cutaway_default_description_and_custom_description(self):
        sc = ca.get_scene("elevator_safety_drop")
        self.assertIn(HOOK_LINE, sc["default_description"])
        self.assertTrue(sc["default_description"].endswith(ca.AI_DISCLOSURE))
        d = sh.with_hook_guide(ca.with_ai_disclosure("커스텀 설명"), main_url="https://youtu.be/X",
                               ai_disclosure=ca.AI_DISCLOSURE)
        self.assertTrue(d.startswith("커스텀 설명"))
        self.assertTrue(d.endswith(ca.AI_DISCLOSURE))
        self.assertIn(HOOK_LINE, d)

    def test_cutaway_hook_composited_in_render_video(self):
        """render_video(hook=...) — 마지막 구간 프레임에만 훅 레이어가 합성된다(길이 그대로)."""
        td = tempfile.mkdtemp(prefix="hm2374_cv_")
        self.addCleanup(shutil.rmtree, td, True)
        sc = ca.get_scene("elevator_safety_drop")
        tl = ca.Timeline([0.0, 0.5, 1.0, 1.5, 2.0, 2.5], [0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
        bg = ca.build_bg(sc)
        import wave
        import numpy as np
        wav = os.path.join(td, "a.wav")
        n = int(48000 * 1.0)
        pcm = (0.05 * np.sin(np.arange(n) * 0.05) * 32767).astype(np.int16)
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(pcm.tobytes())
        mp4 = os.path.join(td, "v.mp4")
        hk = {"enabled": True, "sec": 2.0, "line": HOOK_LINE, "ctaText": CTA, "fps": 8}
        video_mod_out = ca.render_video(sc, bg, tl, mp4, wav, FFMPEG, fps=30, crf="32",
                                        preset="ultrafast", total_seconds=1.0,
                                        hook=hk, sharpen="null")
        self.assertEqual(int(video_mod_out.get("frames") or 0), 30)
        info = _probe(mp4)
        self.assertAlmostEqual(float(info["format"]["duration"]), 1.0, delta=0.2)
        # 0.5초 부근에는 훅이 이미 시작(1.0-2.0 → 0) → 골드 배지 픽셀 존재
        # v2.3.77 — 훅 CTA 배지는 유튜브 쇼츠 UI 위(1080×1920 좌표 986~1056 → 2K ×4/3 ≈ 1315~1408)
        p = os.path.join(td, "f.png")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", "0.3", "-i", mp4, "-frames:v", "1", p],
                       check=True)
        im = Image.open(p).convert("RGB")
        self.assertEqual(im.size, (ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H))
        from engine import shorts_safe
        _cb = sh.make_layer("cutaway", 0)[1]["ctaBox"]
        _s = ca.CUTAWAY_OUT_W / float(ca.W)
        _x0, _y0 = int(_cb[0] * _s), int(_cb[1] * _s)
        _x1, _y1 = int(_cb[2] * _s), int(_cb[3] * _s)
        gold = 0
        for x in range(max(0, _x0), min(im.size[0], _x1), 8):
            for y in range(max(0, _y0), min(im.size[1], _y1), 8):
                r, g, b = im.getpixel((x, y))
                if r > 220 and g > 170 and b < 130:
                    gold += 1
        self.assertGreater(gold, 30)
        self.assertLessEqual(_y1, int(shorts_safe.safe_bottom(ca.H) * _s) + 2)   # 유튜브 쇼츠 UI 위


# ================================================================ ⑦ CTR 썸네일 공식
class ThumbnailCtrTest(unittest.TestCase):
    def test_compact_ctr_lines(self):
        lines = ["2026년 국민연금 3.6% 인상 총정리", "50~60대가 몰라서 매달 손해 보는 연금·생활비 실수 5가지"]
        out = thumb_mod.compact_ctr_lines(lines, limit=2)
        self.assertEqual(len(out), 2)
        for t in out:
            self.assertLessEqual(len(t.split()), 5)
            self.assertGreaterEqual(len(t), 2)
        self.assertIn("2026년", out[0])
        self.assertIn("3.6%", out[0])
        # 설명 어미·수식어 제거
        out2 = thumb_mod.compact_ctr_lines(["엘리베이터가 정말 떨어지는 이유를 알아봅겠습니다"], limit=1)
        self.assertEqual(len(out2[0].split()) <= 5, True)
        # 비면 제목에서 채운다
        out3 = thumb_mod.compact_ctr_lines([], title="15층 엘리베이터, 정말 떨어질까?", limit=2)
        self.assertTrue(1 <= len(out3) <= 2)

    def test_ctr_font_is_extra_bold_bundle(self):
        fp = thumb_mod.ctr_font("extrabold")
        self.assertTrue(fp and os.path.isfile(fp))
        self.assertTrue(fp.lower().endswith((".otf", ".ttf", ".ttc")))

    def test_make_photo_thumbnail_ctr_formula(self):
        td = tempfile.mkdtemp(prefix="hm2374_th_")
        self.addCleanup(shutil.rmtree, td, True)
        img = os.path.join(td, "p.png")
        Image.new("RGB", (1280, 720), (150, 170, 190)).save(img, "JPEG")
        out = os.path.join(td, "t.png")
        lo = {}
        thumb_mod.make_photo_thumbnail(
            img, out, lines=["2026년 국민연금 3.6% 인상 총정리", "월 12만 원 놓치면 손해"],
            badge="머니체크 TV", layout_out=lo)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(lo.get("ctrFormula"),
                         "v2.3.74-extraBold-yellow-white-thick-outline-shadow")
        self.assertTrue(str(lo.get("fontPath") or "").lower().endswith((".otf", ".ttf", ".ttc")))
        self.assertGreaterEqual(int(lo.get("stroke") or 0), 5)
        self.assertEqual(len(lo.get("lines") or []), 2)
        im = Image.open(out).convert("RGB")
        yellow = 0
        for x in range(0, im.size[0], 3):
            for y in range(0, im.size[1], 3):
                r, g, b = im.getpixel((x, y))
                if r > 230 and g > 190 and b < 80:
                    yellow += 1
        self.assertGreater(yellow, 200)


# ================================================================ ⑧ 다중 반전 · 머니체크 카드
class MultiTwistMoneyTest(unittest.TestCase):
    def test_curiosity_multi_twist_rules(self):
        rules = cu.script_rules(5, topic="엘리베이터")
        self.assertIn("다중 반전 구조", rules)
        self.assertIn(HOOK_LINE, rules)
        self.assertIn("3번", rules)
        self.assertIn("다중 반전", cu.narration_hint(5, topic="엘리베이터"))
        self.assertIn("진짜 이유는", cu.narration_hint(5, topic="엘리베이터"))
        pp = cu.plan_prompt("자료", "엘리베이터", 5, 26)
        self.assertIn("1번 반전", pp)
        self.assertIn("3번 결정적 반전", pp)

    def test_multi_twist_report(self):
        scenes = [{"text": "다들 믿는 통념입니다. 사실은 아닙니다."}] * 3 + \
                 [{"text": "그런데 여기엔 함정이 있습니다."}] * 3 + \
                 [{"text": "진짜 이유는 바로 이 구조입니다."}] * 3
        rep = cu.multi_twist_report(scenes)
        self.assertTrue(rep["ok"])
        self.assertGreater(rep["counts"]["late"], 0)
        self.assertIn("다중 반전 구조", cu.multi_twist_text(rep))
        self.assertFalse(cu.multi_twist_report([])["ok"])

    def test_moneycheck_rules_in_script_rules_and_plan(self):
        self.assertEqual(fmts.detect("health", "", "", "", "", "국민연금 조기수령 손해 5가지"),
                         fmts.MONEYCHECK)
        r = health_mod.script_rules("", 5, topic="국민연금 조기수령 손해 5가지")
        self.assertIn("머니체크 TV", r)
        self.assertIn("체크리스트 요약 카드", r)
        self.assertIn("내 돈", r)
        # 운동 주제에는 붙지 않는다
        r2 = health_mod.script_rules("squat", 5, topic="스쿼트 자세")
        self.assertNotIn("MONEYCHECK", r2)
        self.assertIn("머니체크 TV", health_mod.narration_hint("", 5, topic="국민연금 조기수령 손해"))

    def test_moneycheck_slide_draws(self):
        td = tempfile.mkdtemp(prefix="hm2374_mc_")
        self.addCleanup(shutil.rmtree, td, True)
        sl_big = {"type": "big_number", "number": "월 12만 원", "label": "매달 나가는 돈",
                  "sub": "10년이면 1,440만 원"}
        sl_chk = {"type": "checklist", "title": "오늘 확인할 것 4가지",
                  "items": ["조기수령 조건", "피부양자 기준", "소득인정액", "부부 감액"]}
        p1 = health_mod.render_still(sl_big, 0, 4, os.path.join(td, "a.png"),
                                     watermark="머니체크 TV", fmt="moneycheck")
        p2 = health_mod.render_still(sl_chk, 1, 4, os.path.join(td, "b.png"),
                                     watermark="머니체크 TV", fmt="moneycheck")
        self.assertTrue(os.path.isfile(p1) and os.path.isfile(p2))
        # fmt 없이도 기존처럼 그려진다
        p3 = health_mod.render_still(sl_big, 0, 4, os.path.join(td, "c.png"))
        self.assertTrue(os.path.isfile(p3))
        im = Image.open(p1).convert("RGB")
        self.assertEqual(im.size, (health_mod.W, health_mod.H))
        # `_moneycheck` 표시가 draw_slide 에서 붙는지: 소스 확인
        src = _read(os.path.join("engine", "health.py"))
        self.assertIn("_moneycheck", src)
        self.assertIn("fmt_of_topic", src)
        self.assertIn("fmt=fmt", src)


# ================================================================ ⑨ 대본 90% 살리기 · 시간 상한
class ScriptSalvageTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(script_mod.SALVAGE_RATIO, 0.90)
        self.assertEqual(script_mod.PLAN_STAGE_BUDGET, 420)
        self.assertEqual(script_mod.SCRIPT_STAGE_BUDGET, 1800)
        self.assertLessEqual(script_mod.SCRIPT_STAGE_BUDGET, 30 * 60)

    def _curio_scenes(self, per_scene):
        return [{"text": "가" * (per_scene - 1) + ".", "no": i + 1} for i in range(26)]

    def test_script_health_min_ratio(self):
        sp = __import__("engine.pace", fromlist=["x"]).curiosity_spec()
        mn = int(sp["charsMin"])
        self.assertEqual(mn, 2200)
        # 2,126자 = 96.6% → strict 실패 · min_ratio=0.9 통과
        total_target = 2126
        per = total_target // 26
        scenes = self._curio_scenes(per)
        total = sum(len(s["text"]) for s in scenes)
        h = script_mod.script_health(scenes, 5, 26, mode="health", preset="curiosity")
        self.assertFalse(h["ok"])
        self.assertEqual(script_mod.script_shortfall(scenes, h), "short")
        h2 = script_mod.script_health(scenes, 5, 26, mode="health", preset="curiosity",
                                      min_ratio=script_mod.SALVAGE_RATIO)
        self.assertTrue(h2["ok"], h2.get("reasons"))
        self.assertEqual(h2["minCharsOriginal"], mn)
        self.assertLess(h2["minChars"], mn)
        self.assertIn("살림", script_mod.health_text(h2))
        # 90% 미만(예: 1,200자)은 살리지 않는다
        bad = self._curio_scenes(46)
        hb = script_mod.script_health(bad, 5, 26, mode="health", preset="curiosity")
        self.assertFalse(hb["ok"])
        self.assertEqual(script_mod.script_shortfall(bad, hb), "")
        hb2 = script_mod.script_health(bad, 5, 26, mode="health", preset="curiosity",
                                       min_ratio=script_mod.SALVAGE_RATIO)
        self.assertFalse(hb2["ok"])

    def test_shortfall_not_for_scene_or_cut_problems(self):
        # 장면 수 문제 + 글자 부족 → 살리지 않는다
        sc = [{"text": "가" * 90 + "."} for _ in range(4)]
        h = script_mod.script_health(sc, 5, 26, mode="health", preset="curiosity")
        self.assertFalse(h["ok"])
        self.assertEqual(script_mod.script_shortfall(sc, h), "")
        # 잘린 문장 → 살리지 않는다
        sc2 = self._curio_scenes(85)
        sc2[3]["text"] = "아픈 남편을 대신해 차가"
        h2 = script_mod.script_health(sc2, 5, 26, mode="health", preset="curiosity")
        self.assertEqual(script_mod.script_shortfall(sc2, h2), "")

    def test_augment_short_script_one_call(self):
        calls = []

        class FakeG(object):
            def generate(self, prompt, **kw):
                calls.append(prompt)
                out = []
                for i in (4, 10, 20):
                    out.append("[[장면 %d]]\n%s" % (
                        i, ("가" * 84 + ". ") * 3))
                return "\n".join(out)

        scenes = self._curio_scenes(81)        # 26×81 ≈ 2,106자
        total0 = sum(len(s["text"]) for s in scenes)
        out = script_mod.augment_short_script(FakeG(), {"title": "엘리베이터"}, scenes, "자료",
                                              need_chars=94, log=lambda *a: None,
                                              mode="health", preset="curiosity")
        self.assertEqual(len(calls), 1)        # 보강 호출 1회
        self.assertEqual(out["augmented"], 3)
        self.assertGreater(out["chars"], total0)
        self.assertGreaterEqual(out["chars"], 2200)
        # 보강 뒤 strict 관문 통과
        h = script_mod.script_health(out["scenes"], 5, 26, mode="health", preset="curiosity")
        self.assertTrue(h["ok"], h.get("reasons"))

    def test_augment_failure_returns_original(self):
        class BadG(object):
            def generate(self, prompt, **kw):
                raise RuntimeError("timeout")

        scenes = self._curio_scenes(81)
        out = script_mod.augment_short_script(BadG(), {"title": "x"}, scenes, "", 94,
                                              log=lambda *a: None)
        self.assertFalse(out["ok"])
        self.assertEqual(out["chars"], sum(len(s["text"]) for s in scenes))
        self.assertEqual([s["text"] for s in out["scenes"]], [s["text"] for s in scenes])

    def test_stage_budget_guards_exist(self):
        src = _read(os.path.join("engine", "script.py"))
        for key in ("PLAN_STAGE_BUDGET", "SCRIPT_STAGE_BUDGET", "_ask_stage", "_stage_left",
                    "_plan_left", "_call_budget", "대본 단계 전체 시간 상한"):
            self.assertIn(key, src, key)
        # _generate 가 _call_budget 을 예산으로 쓴다
        g_src = src
        self.assertIn("_budget_sec", g_src)
        self.assertIn("_req_to", g_src)

    def test_call_budget_attribute_caps_timeout(self):
        """_call_budget 이 있으면 _http 타임아웃이 남은 시간으로 잘린다(기존 기본은 그대로)."""
        seen = []

        class G(script_mod.Gemini):
            def __init__(self):
                self.log = lambda *a: None
                self.keys = ["K1"]
                self.paid_keys = []
                self.dead = set()
                self.day_dead = set()
                self.cool = {}
                self.cool_mk = {}
                self.models = ["gemini-2.5-flash"]
                self.bad_models = set()
                self.think_off = set()
                self.no_thinking = False
                self.i = 0
                self.discover_models = lambda: ["gemini-2.5-flash"]
                self.last_finish = ""

        g = G()

        def fake_http(url, payload=None, timeout=script_mod.READ_TIMEOUT):
            seen.append(timeout)
            return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

        orig = script_mod._http
        script_mod._http = fake_http
        try:
            g.generate("hi")
            self.assertEqual(seen[0], script_mod.READ_TIMEOUT)       # 기본 그대로
            seen.clear()
            g._call_budget = 25.0
            g.generate("hi")
            self.assertLessEqual(seen[0], 25.0)
            self.assertGreaterEqual(seen[0], 10.0)
        finally:
            script_mod._http = orig
            try:
                g._call_budget = None
            except Exception:
                pass


# ================================================================ ⑩ 기존 기능 보존
class PreserveOldTest(unittest.TestCase):
    def test_shorts_contracts_unchanged(self):
        self.assertEqual(shorts_mod.CARD_SEC, 4.0)
        self.assertEqual(shorts_mod.END_LINE_FIXED, "뒷원리는 아래 관련 동영상")
        self.assertEqual(shorts_mod.end_card_lines("제목")[0], "뒷원리는 아래 관련 동영상")
        self.assertEqual(mon.SHORTS_END_LINE, "뒷원리는 아래 관련 동영상")

    def test_cutaway_contracts_unchanged(self):
        sc = ca.get_scene("elevator_safety_drop")
        self.assertEqual(len(sc["beats"]), 5)
        self.assertEqual(float(sc["nominal"]), 12.0)
        self.assertEqual(ca.render_frame(sc, ca.build_bg(sc), 5.0, ca.build_timeline(sc)).size,
                         (ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H))
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))

    def test_v2373_repair_intact(self):
        src = _read(os.path.join("engine", "health.py"))
        self.assertIn("def repair_similar_shots", src)
        self.assertIn("def reframe_picture", src)
        self.assertIn("repair_similar_shots(", src)
        self.assertIn("similarRepair", src)


if __name__ == "__main__":
    unittest.main()
