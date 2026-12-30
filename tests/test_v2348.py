# -*- coding: utf-8 -*-
"""v2.3.48 — 🔁 기존 편 쇼츠만 다시 굽기 + 단독 업로드 (원격 명령 `reshorts_task`).

    python -m unittest tests.test_v2348 -v

검증
  · 파싱 · kind 별칭 · videoId 조회 · publishMode · upload:true 안전 가드
  · 검수보고(script·chapters) → 장면 계획 되살리기 · v2.3.47 쇼츠 대사(완결 문장)
  · 다시 굽기: 기존 쇼츠 백업 → 새 쇼츠 교체 · 1080×1920 · 본편 하단 자막 잔재 0
  · 단독 업로드(일부공개) · 제목 #Shorts · 설명 본편 링크 · 원장/제작이력 기록
  · 중복 재굽기 차단(force) · OAuth 가드 · 오류 시 기존 쇼츠 보존
  · 미리보기 패키지 보고(검수보고.json·md) · 서버 _remote_execute 배선
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import channels as ch_mod      # noqa: E402
from engine import remote_cmd as rc        # noqa: E402
from engine import remote_upload as ru     # noqa: E402
from engine import reshorts as rs          # noqa: E402
from engine import share as share_mod      # noqa: E402
from engine import shorts as shorts_mod    # noqa: E402
from engine import updater as updater_mod  # noqa: E402
from engine import util as util_mod        # noqa: E402
from engine import version as version_mod  # noqa: E402

TASK_ID = "auto261226-104835-684"
ALGO_ID = "UCDzu0AlMNMF4VlOR70bCafA"
MAIN_URL = "https://youtu.be/R6fTYCtQOqI"

SCRIPT = """# 매일 먹는 이 식습관, 5060 신장 혈관 망치는 5가지 실수

(후킹) 매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?

[장면: 신장 건강 | kidney]
매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?
특히 50대와 60대분들이 자주 범하는 식습관 실수 5가지가 있습니다.
몸에 좋다고 믿었던 식탁 위 습관들이 문제인데요.

[장면: 나트륨 기준 | sodium]
가장 먼저 체크할 수치는 바로 2,000mg입니다.
공개된 하루 나트륨 권장 기준인데요.
"""

CHAPTERS = [{"t": 0, "scene": 0, "label": "도입"},
            {"t": 30, "scene": 1, "label": "나트륨"}]
CAPTION = "특히 50대와 60대분들이 자주 범하는 식습관 실수 5가지가 있습니다."
TITLE = "매일 먹는 이 식습관, 5060 신장 혈관 망치는 5가지 실수"


def _cmd(**kw):
    raw = {"id": "2026-12-26-reshorts-ep4", "kind": "reshorts_task", "approved": True,
           "taskId": TASK_ID, "publishMode": "youtube_unlisted", "upload": True,
           "channelId": "algobomyeon", "minVersion": "2.3.48"}
    raw.update(kw)
    return rc.normalize(raw)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- ① 파싱 · 검증
class ParseTest(unittest.TestCase):
    def test_parse_fields(self):
        c = _cmd()
        self.assertEqual(c["kind"], "reshorts_task")
        self.assertTrue(c["supported"])
        self.assertTrue(c["approved"])
        self.assertEqual(c["taskId"], TASK_ID)
        self.assertEqual(c["videoId"], "")
        self.assertEqual(c["publishMode"], "youtube_unlisted")
        self.assertEqual(c["action"], "unlisted")
        self.assertTrue(c["upload"])
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertFalse(c["force"])
        self.assertEqual(c["minVersion"], "2.3.48")
        self.assertEqual(rc.command_label(c),
                         "🔁 쇼츠 재굽기 · %s (youtube_unlisted)" % TASK_ID)

    def test_kind_aliases(self):
        for kind in ("reshorts_task", "reshorts", "reshorts-task", "reshoot_shorts",
                     "shorts_reshoot", "shorts_remake", "reshoot", "RESHORTS_TASK"):
            c = _cmd(kind=kind)
            self.assertEqual(c["kind"], "reshorts_task", kind)
            self.assertTrue(c["supported"], kind)

    def test_video_id_lookup_field_and_label(self):
        c = _cmd(taskId="", videoId="R6fTYCtQOqI")
        self.assertEqual(c["videoId"], "R6fTYCtQOqI")
        self.assertEqual(c["taskId"], "")
        self.assertIn("R6fTYCtQOqI", rc.command_label(c))
        c2 = rc.normalize({"id": "x", "kind": "reshorts_task", "approved": True,
                           "upload": True, "video_id": "ABC123"})
        self.assertEqual(c2["videoId"], "ABC123")

    def test_upload_flag_is_strict_true(self):
        for bad in (False, "true", 1, None):
            self.assertFalse(_cmd(upload=bad)["upload"])


class ValidateTest(unittest.TestCase):
    def test_ok_unlisted_public_schedule(self):
        self.assertTrue(rs.validate(_cmd())["ok"])
        self.assertTrue(rs.validate(_cmd(publishMode="public"))["ok"])
        v = rs.validate(_cmd(publishMode="youtube_schedule", publishAt="2026-12-27T10:00:00+09:00"))
        self.assertTrue(v["ok"])
        self.assertEqual(v["action"], "scheduled")

    def test_upload_false_blocked(self):
        for cmd in (_cmd(upload=False), _cmd(upload="true"), _cmd(upload=None)):
            v = rs.validate(cmd)
            self.assertFalse(v["ok"])
            self.assertEqual(v["code"], "upload_not_allowed")
            self.assertIn("upload:true", v["error"])

    def test_target_missing_or_invalid(self):
        self.assertEqual(rs.validate(_cmd(taskId=""))["code"], "task_id_missing")
        self.assertEqual(rs.validate(_cmd(taskId="", videoId=""))["code"], "task_id_missing")
        self.assertEqual(rs.validate(_cmd(taskId="../evil"))["code"], "task_id_invalid")

    def test_publish_mode_required(self):
        for pm in ("", "weird", "local"):
            v = rs.validate(_cmd(publishMode=pm))
            self.assertFalse(v["ok"], pm)
            self.assertEqual(v["code"], "unsupported_publish_mode")

    def test_schedule_needs_publish_at(self):
        v = rs.validate(_cmd(publishMode="youtube_schedule"))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "publish_at_missing")

    def test_wrong_kind(self):
        v = rs.validate(_cmd(kind="upload_task"))
        self.assertEqual(v["code"], "wrong_kind")


# ---------------------------------------------------------------- ② 검수보고 → 장면 계획
class ScenePlanTest(unittest.TestCase):
    def test_parse_script_scenes(self):
        texts = rs.parse_script_scenes(SCRIPT)
        self.assertEqual(len(texts), 2)
        self.assertIn("특히 50대와 60대분들이 자주 범하는", texts[0])
        self.assertNotIn("(후킹)", texts[0])
        self.assertNotIn("# ", texts[0])
        self.assertTrue(texts[1].startswith("가장 먼저"))

    def test_build_scene_plan_from_report(self):
        rep = {"script": SCRIPT, "chapters": CHAPTERS, "duration": 90}
        plan, scenes, dur, err = rs.build_scene_plan(rep)
        self.assertEqual(err, "")
        self.assertEqual(dur, 90.0)
        self.assertEqual(len(plan), 2)
        self.assertAlmostEqual(plan[0]["duration"], 30.0)
        self.assertAlmostEqual(plan[1]["duration"], 60.0)
        self.assertEqual(scenes[0]["text"], plan[0]["text"])

    def test_build_scene_plan_missing_data(self):
        _, _, _, err = rs.build_scene_plan({"script": "", "chapters": CHAPTERS, "duration": 90})
        self.assertIn("reshoot_data_missing", err)
        _, _, _, err = rs.build_scene_plan({"script": SCRIPT, "chapters": [], "duration": 90})
        self.assertIn("reshoot_data_missing", err)
        _, _, _, err = rs.build_scene_plan({"script": "# 제목만", "chapters": CHAPTERS})
        self.assertIn("reshoot_data_missing", err)

    def test_v2347_caption_is_complete_sentence(self):
        rep = {"script": SCRIPT, "chapters": CHAPTERS, "duration": 90}
        plan, scenes, dur, _ = rs.build_scene_plan(rep)
        start, sec = shorts_mod.pick_window(plan, scenes, dur, target=32.0, card_sec=4.0, xfade=0.0)
        self.assertEqual(start, 0.0)
        # v2.3.77 — 본편 앞부분(0~45초)에서 뽑고 끝을 문장 경계(21.82초)에 맞춘다(길이는 늘리지 않는다)
        self.assertLessEqual(sec, 28.0)
        self.assertGreaterEqual(sec, shorts_mod.SHORTS_MIN_BODY)
        ends = shorts_mod.sentence_ends(plan, scenes, xfade=0.0)
        self.assertTrue(any(abs(e - round(start + sec, 2)) <= 0.05 for e in ends), ends)
        cap = shorts_mod.pick_caption(plan, scenes, start, sec, xfade=0.0)
        self.assertEqual(cap, CAPTION)
        self.assertFalse(cap.endswith("범하"))


# ---------------------------------------------------------------- ③ 다시 굽기 (실제 ffmpeg)
class RebakeFfmpegTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2348_rb_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.ffmpeg, self.ffprobe = util_mod.find_ffmpeg()
        if not self.ffmpeg:
            self.skipTest("ffmpeg 없음")
        self.folder = os.path.join(self.td, "2026-12-26_1048_테스트")
        os.makedirs(self.folder)
        self.src = os.path.join(self.folder, "본편.mp4")
        # 위 80% = 하늘색, 아래 20% = 순빨강(본편 하단 구워진 자막 영역 모사) · 12초
        vf = ("drawbox=x=0:y=0:w=iw:h=ih:color=0x9CCBEA:t=fill,"
              "drawbox=x=0:y=ih*0.80:w=iw:h=ih*0.20:color=0xFF0000:t=fill")
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=0x9CCBEA:size=1920x1080:rate=25:duration=12",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=12",
                        "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", self.src], check=True)
        self.old_shorts = os.path.join(self.folder, "쇼츠_예고편.mp4")
        with open(self.old_shorts, "wb") as f:
            f.write(b"OLD-SHORTS-BYTES" * 16)
        self.report = {"mode": "health", "title": TITLE, "script": SCRIPT,
                       "chapters": CHAPTERS, "duration": 12, "video": "본편.mp4",
                       "shorts": "쇼츠_예고편.mp4", "youtubeUrl": MAIN_URL}
        self.meta = {"title": TITLE, "titles": [TITLE], "mode": "health"}

    def _frame(self, mp4, at=1.0):
        from PIL import Image
        shot = os.path.join(self.td, "shot.png")
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-ss", "%.2f" % at, "-i", mp4,
                        "-frames:v", "1", shot], check=True)
        return Image.open(shot).convert("RGB")

    def test_rebake_backs_up_old_and_renders_v2347_quality(self):
        info = rs.rebake(self.folder, self.report, self.meta, {"pace": {}},
                         channel_name="알고보면 TV", ffmpeg=self.ffmpeg, ffprobe=self.ffprobe)
        self.assertTrue(info["ok"], info)
        self.assertEqual(info["width"], 1080)
        self.assertEqual(info["height"], 1920)
        self.assertEqual(info["badge"], "알고보면")
        self.assertEqual(info["backup"], "쇼츠_예고편_구버전.mp4")
        self.assertEqual(info["caption"], CAPTION)
        # 기존 쇼츠는 백업으로, 새 쇼츠는 1080×1920 영상으로 교체
        with open(os.path.join(self.folder, "쇼츠_예고편_구버전.mp4"), "rb") as f:
            self.assertEqual(f.read(), b"OLD-SHORTS-BYTES" * 16)
        vok, vinfo = rs.video_mod.check_video(self.old_shorts, self.ffprobe)
        self.assertTrue(vok)
        self.assertEqual((vinfo["width"], vinfo["height"]), (1080, 1920))
        self.assertGreater(vinfo["duration"], 5.0)
        self.assertAlmostEqual(info["sec"], info["bodySec"] + 4.0, places=1)
        # 본편 하단(빨강) 자막 영역이 쇼츠에 1픽셀도 남지 않는다
        im = self._frame(self.old_shorts, at=1.0)
        red = sum(1 for r, g, b in im.getdata() if r > 180 and g < 80 and b < 80)
        self.assertEqual(red, 0)
        # 프레임 PNG(제목·자막 칩)도 새로 남는다
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "쇼츠_프레임.png")))
        self.assertEqual(info["frame"]["subtitleLines"], ["특히 50대와 60대분들이 자주 범하는",
                                                          "식습관 실수 5가지가 있습니다."])

    def test_rebake_unsupported_mode_keeps_old(self):
        rep = dict(self.report, mode="history")
        info = rs.rebake(self.folder, rep, self.meta, {}, channel_name="알고보면 TV",
                         ffmpeg=self.ffmpeg, ffprobe=self.ffprobe)
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "unsupported_mode")
        with open(self.old_shorts, "rb") as f:
            self.assertEqual(f.read(), b"OLD-SHORTS-BYTES" * 16)

    def test_rebake_missing_data_keeps_old(self):
        rep = dict(self.report, script="")
        info = rs.rebake(self.folder, rep, self.meta, {}, channel_name="알고보면 TV",
                         ffmpeg=self.ffmpeg, ffprobe=self.ffprobe)
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "reshoot_data_missing")
        with open(self.old_shorts, "rb") as f:
            self.assertEqual(f.read(), b"OLD-SHORTS-BYTES" * 16)

    def test_rebake_render_failure_keeps_old(self):
        def boom(*a, **k):
            raise RuntimeError("ffmpeg 실패")
        with mock.patch.object(rs.video_mod, "make_card_shorts", side_effect=boom):
            info = rs.rebake(self.folder, self.report, self.meta, {}, channel_name="알고보면 TV",
                             ffmpeg=self.ffmpeg, ffprobe=self.ffprobe)
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "render_failed")
        with open(self.old_shorts, "rb") as f:
            self.assertEqual(f.read(), b"OLD-SHORTS-BYTES" * 16)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "쇼츠_예고편_구버전.mp4")))


# ---------------------------------------------------------------- ③-2 세로 프레임 자막이 칩 안에 들어온다
class FrameFitTest(unittest.TestCase):
    def test_short_caption_stays_inside_chip(self):
        from PIL import Image, ImageDraw, ImageFont
        from engine import thumbnail as thumb_mod
        td = tempfile.mkdtemp(prefix="hm2348_fr_")
        self.addCleanup(shutil.rmtree, td, True)
        cap = "매달 15만 원씩 새나가고 있다면 어떨까요?"
        info = shorts_mod.make_health_frame(os.path.join(td, "f.png"),
                                             title="5060 매달 15만원 손해 보는 연금 건보료 실수 5가지",
                                             subtitle=cap, badge="머니체크")
        self.assertEqual(" ".join(info["subtitleLines"]), cap)
        bx0, by0, bx1, by1 = info["subtitle"]
        fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
        font = ImageFont.truetype(fp, int(info["subtitleSize"]))
        d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        w = max(d.textlength(ln, font=font) for ln in info["subtitleLines"])
        room = (bx1 - bx0) - 8 - 10 - 2 * 20      # 좌측 바·간격·좌우 여백을 뺀 칩 안쪽
        self.assertLessEqual(w, room + 0.5, "글씨가 칩 오른쪽 테두리 밖으로 넘치지 않는다")
        self.assertGreaterEqual(bx0, info["safe"]["left"])
        self.assertLessEqual(bx1, info["safe"]["right"])


# ---------------------------------------------------------------- ④ 실행 (mock 업로더)
class RunTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2348_run_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(self._restore)
        self.settings = {"geminiKeys": ["k"], "mode": "health"}
        util_mod.write_json(util_mod.SETTINGS_PATH, self.settings)
        self.folder = os.path.join(self.td, "영상", "건강창고", "2026-12-26_1048_테스트")
        self._make_episode(self.folder)
        self._write_history()
        self.calls = []
        self.uploads = []
        self.previews = []

    def _restore(self):
        util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT = self.old

    def _make_episode(self, folder):
        os.makedirs(folder, exist_ok=True)
        for n, data in (("본편.mp4", b"0" * 2048), ("쇼츠_예고편.mp4", b"OLD" * 64),
                        ("썸네일.png", b"\x89PNG" + b"0" * 64)):
            with open(os.path.join(folder, n), "wb") as f:
                f.write(data)
        util_mod.write_json(os.path.join(folder, "메타.json"), {
            "title": TITLE, "titles": [TITLE, "대체 제목"], "mode": "health", "preset": "squat",
            "description": "설명 첫 문장.\n\n[안내] 안내", "hashtags": ["#알고보면TV", "#신장건강"],
            "tags": ["신장건강", "혈관건강"], "pinned_comment": "체크표", "duration": 90,
            "created": "2026-12-26 10:48"})
        util_mod.write_json(os.path.join(folder, "검수보고.json"), {
            "kind": "히스토리메이커 검수보고", "version": "2.3.45", "title": TITLE,
            "mode": "health", "folder": folder, "video": "본편.mp4",
            "shorts": "쇼츠_예고편.mp4", "thumbnail": "썸네일.png", "duration": 90,
            "youtubeUrl": MAIN_URL, "shortsUrl": "https://youtu.be/Idu21Auta5g",
            "shortsId": "Idu21Auta5g",
            "upload": {"status": "done", "action": "unlisted", "videoId": "R6fTYCtQOqI",
                       "url": MAIN_URL, "privacy": "unlisted"},
            "script": SCRIPT, "chapters": CHAPTERS, "created": "2026-12-26 11:56:00"})

    def _write_history(self, rows=None, name="제작이력.json"):
        if rows is None:
            rows = [{"title": TITLE, "input": "식습관", "folder": self.folder,
                     "videoId": "R6fTYCtQOqI", "shortsId": "Idu21Auta5g", "action": "unlisted",
                     "privacy": "unlisted", "publishAt": "", "duration": 90, "batch": TASK_ID,
                     "channelId": "algobomyeon", "axis": "health",
                     "created": "2026-12-26 11:56:00"}]
        util_mod.write_json(os.path.join(self.td, name), rows)

    def _fake_rebake(self, folder, report, meta, settings, channel_name="", log=None, **kw):
        self.calls.append(("rebake", channel_name, os.path.basename(folder)))
        sp = os.path.join(folder, "쇼츠_예고편.mp4")
        old = sp + ".bak"
        if os.path.isfile(sp):
            os.replace(sp, old)
        with open(sp, "wb") as f:
            f.write(b"NEW-SHORTS-BYTES" * 16)
        return {"ok": True, "code": "", "error": "", "start": 0.0, "sec": 32.0, "bodySec": 28.0,
                "caption": CAPTION, "hookTitle": TITLE, "badge": "알고보면",
                "backup": os.path.basename(old), "shorts": "쇼츠_예고편.mp4", "shortsPath": sp,
                "duration": 32.0, "width": 1080, "height": 1920, "size": 1024,
                "frame": {"size": [720, 1280], "badge": "알고보면", "titleText": TITLE,
                          "titleLines": ["매일 먹는 이 식습관, 5060 신장", "혈관 망치는 5가지 실수"],
                          "subtitleLines": ["특히 50대와 60대분들이 자주 범하는",
                                            "식습관 실수 5가지가 있습니다."],
                          "titleSize": 34, "subtitleSize": 34},
                "scenes": 2, "video": "본편.mp4"}

    def _fake_preview(self, folder, info, meta, report, prof, up_info, settings, log=None, **kw):
        self.previews.append({"folder": folder, "info": dict(info), "upload": dict(up_info),
                              "channel": prof.get("id")})
        return {"ok": True, "folder": "sync/history_previews/20261226104821_reshorts",
                "commit": "abc123", "reportUrl": "https://raw.githubusercontent.com/x/y",
                "error": ""}

    def _fns(self, connected=True, state="ok", token="TOKEN-ALGO", tok_channel=None,
             token_err=None, upload_result=None, preview=True):
        if tok_channel is None:
            tok_channel = {"id": ALGO_ID, "title": "알고보면 TV"}

        def status_fn(mode, ch_arg):
            self.calls.append(("status", mode, ch_arg))
            return {"connected": connected, "state": state, "tokenPresent": state != "none",
                    "needsReconnect": state == "expired",
                    "reason": "유튜브 로그인이 만료되었습니다" if state == "expired" else ""}

        def token_reader(mode, ch_arg):
            self.calls.append(("reader", mode, ch_arg))
            return {"channel": tok_channel}

        def token_fn(mode, ch_arg):
            self.calls.append(("token", mode, ch_arg))
            if token_err:
                raise RuntimeError(token_err)
            return token

        def upload_fn(shorts_path, title, description, tags, privacy, publish_at, tok, log):
            self.calls.append(("upload", title, privacy, publish_at, tok, tags))
            self.uploads.append({"path": shorts_path, "title": title, "description": description,
                                 "tags": tags, "privacy": privacy, "publish_at": publish_at,
                                 "token": tok})
            if callable(upload_result):
                return upload_result(shorts_path, title, description, tags, privacy, publish_at,
                                     tok, log)
            if upload_result is not None:
                return upload_result
            return {"videoId": "SHNEW123", "url": "https://youtu.be/SHNEW123",
                    "privacy": privacy, "publishAt": publish_at or "",
                    "title": title}

        return dict(settings=util_mod.load_settings(), base=self.td,
                    ledger_path_=rs.ledger_path(self.td), status_fn=status_fn,
                    token_fn=token_fn, token_reader=token_reader, upload_fn=upload_fn,
                    publish_preview=preview)

    def _run(self, cmd=None, **kw):
        with mock.patch.object(rs, "rebake", side_effect=self._fake_rebake), \
                mock.patch.object(rs, "build_preview", side_effect=self._fake_preview):
            return rs.run(cmd or _cmd(), **self._fns(**kw))

    # -- 성공
    def test_success_unlisted(self):
        res = self._run()
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "reshooted")
        self.assertEqual(res["shortsId"], "SHNEW123")
        self.assertEqual(res["url"], "https://youtu.be/SHNEW123")
        self.assertEqual(res["videoId"], "")
        self.assertIn("https://youtu.be/SHNEW123", res["message"])
        self.assertIn("unlisted", res["message"])
        self.assertEqual(res["caption"], CAPTION)
        # 업로더에 넘어간 값 — 쇼츠 단독 · 일부공개 · 기존 규칙(#Shorts · 본편 링크 · 태그)
        up = self.uploads[0]
        self.assertTrue(up["path"].endswith("쇼츠_예고편.mp4"))
        self.assertEqual(up["title"], TITLE + " #Shorts")
        self.assertIn("본편에서 이어집니다", up["description"])
        self.assertIn("▶ " + TITLE, up["description"])
        self.assertIn("본편 전체 보기 " + MAIN_URL, up["description"])
        self.assertIn("#Shorts", up["description"])
        self.assertIn("#알고보면TV", up["description"])
        self.assertIn("신장건강", up["tags"])
        self.assertEqual(up["privacy"], "unlisted")
        self.assertIsNone(up["publish_at"])
        self.assertEqual(up["token"], "TOKEN-ALGO")
        # 1호 승계 채널은 ch_arg ""
        self.assertIn(("status", "health", ""), self.calls)
        self.assertIn(("token", "health", ""), self.calls)
        # 원장 · 제작이력 — 새 쇼츠 ID 만 따로, 기존 본편 videoId·shortsId 불변
        led = rs.load_ledger(rs.ledger_path(self.td))
        self.assertEqual(led[TASK_ID]["shortsId"], "SHNEW123")
        self.assertEqual(led[TASK_ID]["url"], "https://youtu.be/SHNEW123")
        self.assertEqual(led[TASK_ID]["channelId"], "algobomyeon")
        self.assertEqual(led[TASK_ID]["caption"], CAPTION)
        rows = util_mod.read_json(os.path.join(self.td, "제작이력.json"), [])
        self.assertEqual(rows[0]["videoId"], "R6fTYCtQOqI")
        self.assertEqual(rows[0]["shortsId"], "Idu21Auta5g")
        self.assertEqual(rows[0]["reshortsId"], "SHNEW123")
        self.assertEqual(rows[0]["reshortsUrl"], "https://youtu.be/SHNEW123")
        self.assertEqual(rows[0]["reshortsPrivacy"], "unlisted")
        # 미리보기 패키지 호출
        self.assertEqual(len(self.previews), 1)
        self.assertEqual(self.previews[0]["upload"]["url"], "https://youtu.be/SHNEW123")
        self.assertIn("sync/history_previews/", res["message"])
        # 본편은 건드리지 않았다 (본편.mp4 그대로 · 본편 업로드 호출 없음)
        with open(os.path.join(self.folder, "본편.mp4"), "rb") as f:
            self.assertEqual(f.read(), b"0" * 2048)
        self.assertFalse(any(c[0] == "upload_episode" for c in self.calls))

    def test_public_action(self):
        res = self._run(_cmd(publishMode="public"))
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.uploads[0]["privacy"], "public")

    def test_schedule_action(self):
        res = self._run(_cmd(publishMode="youtube_schedule", publishAt="2026-12-27T10:00:00+09:00"))
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.uploads[0]["privacy"], "private")
        self.assertEqual(self.uploads[0]["publish_at"], "2026-12-27T10:00:00+09:00")

    def test_moneycheck_uses_own_token(self):
        res = self._run(_cmd(channelId="moneycheck"), token="TOKEN-MONEY")
        self.assertTrue(res["ok"], res)
        self.assertIn(("token", "health", "moneycheck"), self.calls)
        self.assertEqual(self.uploads[0]["token"], "TOKEN-MONEY")
        self.assertEqual(self.previews[0]["channel"], "moneycheck")

    def test_video_id_lookup(self):
        res = self._run(_cmd(taskId="", videoId="R6fTYCtQOqI"))
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["batchId"], TASK_ID)
        self.assertEqual(rs.load_ledger(rs.ledger_path(self.td))[TASK_ID]["shortsId"], "SHNEW123")

    # -- 안전 가드
    def test_upload_false_never_runs(self):
        res = self._run(_cmd(upload=False))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_not_allowed")
        self.assertEqual(self.uploads, [])
        self.assertEqual(self.previews, [])

    def test_task_not_found(self):
        res = self._run(_cmd(taskId="auto261226-999999-000"))
        self.assertEqual(res["code"], "task_not_found")
        self.assertEqual(self.uploads, [])

    def test_missing_report_blocked(self):
        os.remove(os.path.join(self.folder, "검수보고.json"))
        res = self._run()
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertEqual(self.uploads, [])

    def test_report_without_script_blocked(self):
        rep = util_mod.read_json(os.path.join(self.folder, "검수보고.json"), {})
        rep["script"] = ""
        util_mod.write_json(os.path.join(self.folder, "검수보고.json"), rep)
        res = self._run()
        self.assertEqual(res["code"], "reshoot_data_missing")
        self.assertEqual(self.uploads, [])

    def test_non_health_mode_blocked(self):
        rep = util_mod.read_json(os.path.join(self.folder, "검수보고.json"), {})
        rep["mode"] = "history"
        util_mod.write_json(os.path.join(self.folder, "검수보고.json"), rep)
        meta = util_mod.read_json(os.path.join(self.folder, "메타.json"), {})
        meta["mode"] = "history"
        util_mod.write_json(os.path.join(self.folder, "메타.json"), meta)
        res = self._run()
        self.assertEqual(res["code"], "unsupported_mode")
        self.assertEqual(self.uploads, [])

    def test_channel_not_found(self):
        res = self._run(_cmd(channelId="nope"))
        self.assertEqual(res["code"], "channel_not_found")

    def test_duplicate_skipped_and_force(self):
        first = self._run()
        self.assertTrue(first["ok"])
        self.assertEqual(len(self.uploads), 1)
        self.calls.clear()
        second = self._run(_cmd(id="2026-12-26-reshorts-ep4-again"))
        self.assertTrue(second["ok"])
        self.assertTrue(second["skipped"])
        self.assertEqual(second["code"], "already_reshooted")
        self.assertEqual(second["shortsId"], "SHNEW123")
        self.assertEqual(len(self.uploads), 1, "두 번째는 다시 굽거나 올리지 않는다")
        self.assertFalse(any(c[0] == "rebake" for c in self.calls))
        forced = self._run(_cmd(id="2026-12-26-reshorts-ep4-force", force=True))
        self.assertTrue(forced["ok"])
        self.assertFalse(forced.get("skipped"))
        self.assertEqual(len(self.uploads), 2)

    # -- OAuth
    def test_oauth_missing_moneycheck_uses_own_token_only(self):
        res = self._run(_cmd(channelId="moneycheck"), connected=False, state="none")
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_missing")
        self.assertIn("머니체크 TV", res["error"])
        self.assertIn("youtube_token_moneycheck.json", res["error"])
        self.assertIn(("status", "health", "moneycheck"), self.calls)
        self.assertNotIn(("status", "health", ""), self.calls)
        self.assertEqual(self.uploads, [])

    def test_oauth_expired_and_mismatch_and_token_failure(self):
        self.assertEqual(self._run(connected=False, state="expired")["code"], "oauth_expired")
        res = self._run(tok_channel={"id": "UC_OTHER", "title": "다른 채널"})
        self.assertEqual(res["code"], "oauth_channel_mismatch")
        self.assertEqual(self._run(token_err="invalid_grant")["code"], "oauth_token_failed")
        self.assertEqual(self._run(token=None)["code"], "oauth_token_failed")
        self.assertEqual(self.uploads, [])

    # -- 업로더 실패
    def test_uploader_raises_and_empty(self):
        def boom(*a, **k):
            raise RuntimeError("유튜브 업로드 한도를 넘었습니다")
        res = self._run(upload_result=boom)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_failed")
        self.assertIn("한도", res["error"])
        self.assertEqual(rs.load_ledger(rs.ledger_path(self.td)), {})
        rows = util_mod.read_json(os.path.join(self.td, "제작이력.json"), [])
        self.assertNotIn("reshortsId", rows[0])

    def test_uploader_empty_response(self):
        res = self._run(upload_result={"status": "error", "error": "quota"})
        self.assertEqual(res["code"], "upload_failed")
        self.assertIn("quota", res["error"])

    # -- 제작이력 2호 파일에서 찾기
    def test_channel_history_file_searched(self):
        os.remove(os.path.join(self.td, "제작이력.json"))
        self._write_history([{"title": "3편", "folder": self.folder, "videoId": "cpWM5NRCucU",
                              "shortsId": "dem1x5j-y58", "batch": "auto261226-134930-740",
                              "channelId": "moneycheck", "created": "2026-12-26 14:45:11"}],
                            name="제작이력_moneycheck.json")
        res = self._run(_cmd(taskId="auto261226-134930-740", channelId="moneycheck"),
                        token="TOKEN-MONEY")
        self.assertTrue(res["ok"], res)
        rows = util_mod.read_json(os.path.join(self.td, "제작이력_moneycheck.json"), [])
        self.assertEqual(rows[0]["videoId"], "cpWM5NRCucU")
        self.assertEqual(rows[0]["shortsId"], "dem1x5j-y58")
        self.assertEqual(rows[0]["reshortsId"], "SHNEW123")


# ---------------------------------------------------------------- ⑤ 미리보기 보고
class PreviewReportTest(unittest.TestCase):
    def setUp(self):
        self.info = {"taskId": TASK_ID, "start": 0.0, "sec": 32.0, "bodySec": 28.0,
                     "caption": CAPTION, "hookTitle": TITLE, "badge": "알고보면",
                     "backup": "쇼츠_예고편_구버전.mp4", "video": "본편.mp4",
                     "width": 1080, "height": 1920, "scenes": 28,
                     "frame": {"subtitleLines": ["특히 50대와 60대분들이 자주 범하는",
                                                 "식습관 실수 5가지가 있습니다."],
                               "titleLines": ["매일 먹는 이 식습관, 5060 신장", "혈관 망치는 5가지 실수"],
                               "subtitleSize": 34, "titleSize": 34},
                     "uploadTitle": TITLE + " #Shorts", "uploadDescription": "본편에서 이어집니다"}
        self.meta = {"title": TITLE}
        self.rep = {"youtubeUrl": MAIN_URL, "shortsUrl": "https://youtu.be/Idu21Auta5g",
                    "shortsId": "Idu21Auta5g"}
        self.prof = {"id": "algobomyeon", "name": "알고보면 TV"}
        self.up = {"status": "done", "action": "unlisted", "videoId": "SHNEW123",
                   "url": "https://youtu.be/SHNEW123", "privacy": "unlisted"}

    def test_report_fields(self):
        prep = rs.preview_report("/x/영상/건강창고/2026-12-26_1048_대한민국 제21대 대통령 선거",
                                 self.info, self.meta, self.rep, self.prof, self.up,
                                 [{"file": "frame_01.jpg", "t": 2.0, "label": "0:02"}],
                                 "콘택트시트.jpg")
        self.assertEqual(prep["kind"], rs.PREVIEW_KIND)
        self.assertEqual(prep["version"], version_mod.VERSION)
        self.assertEqual(prep["shortsUrl"], "https://youtu.be/SHNEW123")
        self.assertEqual(prep["youtubeUrl"], MAIN_URL)
        self.assertEqual(prep["upload"]["privacy"], "unlisted")
        self.assertEqual(prep["shortsSec"], 32.0)
        self.assertEqual(prep["reshoot"]["caption"], CAPTION)
        self.assertEqual(prep["reshoot"]["oldShortsUrl"], "https://youtu.be/Idu21Auta5g")
        self.assertEqual(prep["reshoot"]["startLabel"], "0:00")
        self.assertEqual(prep["reshoot"]["cardSec"], 4.0)
        self.assertEqual(prep["frames"][0]["file"], "frame_01.jpg")
        # 미리보기 폴더는 본편 검수 폴더와 겹치지 않는다 (id 에 _reshorts → 다른 해시)
        gh, folder = share_mod.gh_files(prep, {"검수보고.json": b"{}"})
        self.assertTrue(folder.startswith("sync/history_previews/"))
        self.assertTrue(folder.endswith("_reshorts") is False)
        self.assertNotEqual(folder, "sync/history_previews/20261226134921_ba68c8")
        md = rs.preview_markdown(prep)
        self.assertIn("https://youtu.be/SHNEW123", md)
        self.assertIn(CAPTION, md)
        self.assertIn("32", md)

    def test_build_preview_pushes_package(self):
        td = tempfile.mkdtemp(prefix="hm2348_pv_")
        self.addCleanup(shutil.rmtree, td, True)
        folder = os.path.join(td, "2026-12-26_1048_테스트")
        os.makedirs(folder)
        sp = os.path.join(folder, "쇼츠_예고편.mp4")
        with open(sp, "wb") as f:
            f.write(b"x" * 100)
        info = dict(self.info, shortsPath=sp)
        pushed = []

        def fake_extract(video, work_dir, dur=None, ffmpeg=None, log=None, **kw):
            os.makedirs(work_dir, exist_ok=True)
            for i in (1, 2):
                with open(os.path.join(work_dir, "frame_%02d.jpg" % i), "wb") as f:
                    f.write(b"\xff\xd8" + b"0" * 32)
            with open(os.path.join(work_dir, "콘택트시트.jpg"), "wb") as f:
                f.write(b"\xff\xd8" + b"1" * 64)
            return {"ok": True, "frames": [{"file": "frame_01.jpg", "t": 2.0, "label": "0:02"},
                                           {"file": "frame_02.jpg", "t": 6.0, "label": "0:06"}],
                    "sheet": "콘택트시트.jpg", "error": ""}

        def fake_push(files, cfg, message="", http=None, log=None):
            pushed.append((files, message))
            return {"ok": True, "commit": "c0ffee"}

        with mock.patch.object(rs.share_mod, "extract_frames", side_effect=fake_extract), \
                mock.patch.object(rs.share_mod, "push_github", side_effect=fake_push), \
                mock.patch.object(rs.share_mod, "github_cfg",
                                  return_value={"enabled": True, "token": "t", "repo": "a/b", "branch": "cmd"}):
            out = rs.build_preview(folder, info, self.meta, self.rep, self.prof, self.up,
                                   {"githubToken": "t"}, log=lambda *_: None)
        self.assertTrue(out["ok"], out)
        self.assertTrue(out["folder"].startswith("sync/history_previews/"))
        self.assertEqual(out["commit"], "c0ffee")
        files, msg = pushed[0]
        paths = [p for p, _b in files]
        self.assertTrue(any(p.endswith("/검수보고.json") for p in paths))
        self.assertTrue(any(p.endswith("/검수보고.md") for p in paths))
        self.assertTrue(any(p.endswith("/frames/frame_01.jpg") for p in paths))
        self.assertTrue(any(p.endswith("/콘택트시트.jpg") for p in paths))
        self.assertIn("SHNEW123", msg)
        self.assertTrue(os.path.isfile(os.path.join(folder, rs.LOCAL_REPORT)))


# ---------------------------------------------------------------- ⑥ poll_once · 서버 배선
class PollAndServerTest(unittest.TestCase):
    def test_poll_runs_reshorts_and_records(self):
        td = tempfile.mkdtemp(prefix="hm2348_poll_")
        self.addCleanup(shutil.rmtree, td, True)
        seen = os.path.join(td, ".remote_seen.json")
        rc._reset_state_for_tests()
        self.addCleanup(rc._reset_state_for_tests)
        payload = json.dumps({"approved": True, "commands": [
            {"id": "2026-12-26-reshorts-ep4", "kind": "reshorts_task", "approved": True,
             "taskId": TASK_ID, "publishMode": "youtube_unlisted", "upload": True,
             "channelId": "algobomyeon", "minVersion": "2.3.48"}]}, ensure_ascii=False)
        res = {"ok": True, "code": "reshooted", "shortsId": "SHNEW123", "videoId": "",
               "url": "https://youtu.be/SHNEW123", "batchId": TASK_ID,
               "topics": ["https://youtu.be/SHNEW123"],
               "message": "쇼츠 재굽기 완료 · https://youtu.be/SHNEW123 · unlisted"}
        with mock.patch.object(rc, "fetch", return_value=(payload, "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.48"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=seen,
                               execute=lambda c: res, log=lambda *_: None)
        self.assertEqual(out["status"], "ran")
        st = rc.status(path=seen)
        self.assertEqual(st["lastResult"], "ran")
        self.assertEqual(st["lastMessage"], res["message"])
        info = rc.load_seen(seen)["2026-12-26-reshorts-ep4"]
        self.assertEqual(info["detail"]["shortsId"], "SHNEW123")
        self.assertEqual(info["detail"]["url"], "https://youtu.be/SHNEW123")

    def test_min_version_gate(self):
        td = tempfile.mkdtemp(prefix="hm2348_poll2_")
        self.addCleanup(shutil.rmtree, td, True)
        seen = os.path.join(td, ".remote_seen.json")
        rc._reset_state_for_tests()
        self.addCleanup(rc._reset_state_for_tests)
        payload = json.dumps({"approved": True, "commands": [
            {"id": "r1", "kind": "reshorts_task", "approved": True, "taskId": TASK_ID,
             "publishMode": "youtube_unlisted", "upload": True, "minVersion": "2.3.48"}]})
        with mock.patch.object(rc, "fetch", return_value=(payload, "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.47"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=seen,
                               execute=lambda c: self.fail("낮은 버전에서 실행하면 안 된다"),
                               log=lambda *_: None)
        self.assertEqual(out["status"], "ignored")
        self.assertFalse(rc.is_seen({"id": "r1"}, seen))

    def test_server_wiring_and_guard(self):
        src = _read("서버.py")
        self.assertIn("def _remote_reshorts_task(cmd):", src)
        self.assertIn('if kind == "reshorts_task":', src)
        self.assertIn("from engine import reshorts as rs_mod", src)
        self.assertIn("yt_mod.upload_shorts(shorts_path, title, description", src)
        self.assertIn("rs_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,", src)

        td = tempfile.mkdtemp(prefix="hm2348_srv_")
        self.addCleanup(shutil.rmtree, td, True)
        spec = importlib.util.spec_from_file_location("srv_v2348", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(td, "설정.json")
        util_mod.BASE = td
        util_mod.OUTPUT_ROOT = os.path.join(td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "health"})
        srv.util = util_mod
        # upload 가드 — upload:true 없으면 실행 전에 멈춘다
        with mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
            res = srv._remote_execute(_cmd(upload=False))
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("code"), "upload_not_allowed")
        # 작업 중이면 retry
        srv.RUNNING["id"] = "auto-x"
        try:
            with mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
                res = srv._remote_execute(_cmd(id="r-busy"))
            self.assertFalse(res.get("ok"))
            self.assertTrue(res.get("retry"))
        finally:
            srv.RUNNING["id"] = None

    def test_ledger_and_release_protection(self):
        self.assertTrue(updater_mod._is_protected(".remote_reshorts.json"))
        spec = importlib.util.spec_from_file_location("br_2348", os.path.join(ROOT, "build_release.py"))
        br = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(br)
        self.assertFalse(br.wanted(".remote_reshorts.json", ".remote_reshorts.json"))
        self.assertTrue(br.wanted("engine/reshorts.py", "reshorts.py"))
        self.assertTrue(br.wanted("tests/test_v2348.py", "test_v2348.py"))
        self.assertTrue(updater_mod._is_protected("engine/reshorts.py") is False)


# ---------------------------------------------------------------- ⑦ 버전
class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2348_and_readme(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 48))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, vj.get("zip") or "")
        self.assertEqual(len(vj.get("sha256") or ""), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.48 자세히", readme)


if __name__ == "__main__":
    unittest.main()
