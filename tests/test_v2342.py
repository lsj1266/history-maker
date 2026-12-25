# -*- coding: utf-8 -*-
"""v2.3.42 — 📤 원격 업로드 명령(upload_task): 완성된 로컬 작업을 지정 채널 YouTube 로 올린다.

    python -m unittest tests.test_v2342 -v

검증
  · 파싱 · kind 별칭 · publishMode(youtube_unlisted · youtube_schedule · public) · upload:true 안전 가드
  · 산출물(본편 MP4 · 메타.json · 썸네일) 누락 차단
  · 중복 업로드 차단(원장 · 제작이력 videoId) · force:true 예외
  · 채널 OAuth 누락/만료/불일치/토큰 갱신 실패 차단 (다른 채널로 대신 올리지 않음)
  · mock 업로더 성공 → 원장 · 제작이력 · 채널 upload_history 기록
  · poll_once 연동(minVersion 게이트 · skipped · lastMessage) · 서버 _remote_execute 배선
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import auto as auto_mod        # noqa: E402
from engine import channels as ch_mod      # noqa: E402
from engine import remote_cmd as rc        # noqa: E402
from engine import remote_upload as ru     # noqa: E402
from engine import util as util_mod        # noqa: E402
from engine import version as version_mod  # noqa: E402

TASK_ID = "auto261225-100034-289"
ALGO_ID = "UCDzu0AlMNMF4VlOR70bCafA"


def _cmd(**kw):
    raw = {"id": "2026-12-25-upload-ep4", "kind": "upload_task", "approved": True,
           "taskId": TASK_ID, "publishMode": "youtube_unlisted", "upload": True,
           "channelId": "algobomyeon", "minVersion": "2.3.42", "oneShot": True}
    raw.update(kw)
    return rc.normalize(raw)


# ---------------------------------------------------------------- ① 파싱 · 검증
class ParseTest(unittest.TestCase):
    def test_parse_fields(self):
        c = _cmd()
        self.assertEqual(c["kind"], "upload_task")
        self.assertTrue(c["supported"])
        self.assertTrue(c["approved"])
        self.assertEqual(c["taskId"], TASK_ID)
        self.assertEqual(c["publishMode"], "youtube_unlisted")
        self.assertEqual(c["action"], "unlisted")
        self.assertTrue(c["upload"])
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertFalse(c["force"])
        self.assertTrue(c["comment"])
        self.assertIsNone(c["episode"])
        self.assertEqual(c["minVersion"], "2.3.42")
        self.assertEqual(rc.command_label(c),
                         "📤 원격 업로드 · %s (youtube_unlisted)" % TASK_ID)

    def test_kind_aliases(self):
        for kind in ("upload_task", "uploadtask", "upload-task", "upload", "upload_video",
                     "youtube_upload", "task_upload", "UPLOAD_TASK"):
            c = _cmd(kind=kind)
            self.assertEqual(c["kind"], "upload_task", kind)
            self.assertTrue(c["supported"], kind)

    def test_publish_modes(self):
        self.assertEqual(rc.publish_action("public"), "public")
        self.assertEqual(rc.publish_action("youtube_public"), "public")
        self.assertEqual(rc.publish_action("youtube_unlisted"), "unlisted")
        self.assertEqual(rc.publish_action("youtube_schedule"), "scheduled")
        self.assertEqual(auto_mod.clamp_action("public"), "public")
        self.assertEqual(_cmd(publishMode="public")["action"], "public")
        self.assertEqual(_cmd(publishMode="youtube_schedule")["action"], "scheduled")

    def test_channel_and_option_keys(self):
        c = _cmd(channel_id="moneycheck", force=True, shorts=False, comment=False,
                 publishAt="2026-12-27T10:00:00+09:00", episode=2)
        self.assertEqual(c["channelId"], "moneycheck")
        self.assertTrue(c["force"])
        self.assertFalse(c["shorts"])
        self.assertFalse(c["comment"])
        self.assertEqual(c["publishAt"], "2026-12-27T10:00:00+09:00")
        self.assertEqual(c["episode"], 2)
        req = rc.build_request(c)
        self.assertEqual(req["taskId"], TASK_ID)
        self.assertEqual(req["publishMode"], "youtube_unlisted")
        self.assertTrue(req["force"])
        self.assertFalse(req["comment"])
        self.assertEqual(req["episode"], 2)

    def test_upload_flag_is_strict_true(self):
        self.assertFalse(_cmd(upload="true")["upload"])
        self.assertFalse(_cmd(upload=1)["upload"])
        self.assertFalse(_cmd(upload=False)["upload"])

    def test_normalize_without_task_id(self):
        c = rc.normalize({"id": "x", "kind": "upload_task", "approved": True, "upload": True})
        self.assertTrue(c["supported"])
        self.assertEqual(c["taskId"], "")
        self.assertEqual(c["publishMode"], "")
        self.assertEqual(c["action"], "local")


class ValidateTest(unittest.TestCase):
    def test_ok_unlisted_public_schedule(self):
        self.assertTrue(ru.validate(_cmd())["ok"])
        self.assertTrue(ru.validate(_cmd(publishMode="public"))["ok"])
        v = ru.validate(_cmd(publishMode="youtube_schedule", publishAt="2026-12-27T10:00:00+09:00"))
        self.assertTrue(v["ok"])
        self.assertEqual(v["action"], "scheduled")

    def test_upload_false_blocked(self):
        for cmd in (_cmd(upload=False), _cmd(upload="true"), _cmd(upload=None)):
            v = ru.validate(cmd)
            self.assertFalse(v["ok"])
            self.assertEqual(v["code"], "upload_not_allowed")
            self.assertIn("upload:true", v["error"])

    def test_task_id_missing_or_invalid(self):
        v = ru.validate(_cmd(taskId=""))
        self.assertEqual(v["code"], "task_id_missing")
        v = ru.validate(_cmd(taskId="../evil"))
        self.assertEqual(v["code"], "task_id_invalid")

    def test_publish_mode_required_and_supported(self):
        for pm in ("", "weird", "local"):
            v = ru.validate(_cmd(publishMode=pm))
            self.assertFalse(v["ok"], pm)
            self.assertEqual(v["code"], "unsupported_publish_mode", pm)

    def test_schedule_needs_publish_at(self):
        v = ru.validate(_cmd(publishMode="youtube_schedule"))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "publish_at_missing")


# ---------------------------------------------------------------- ② 실행
class RunTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2342_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(self._restore)
        self.settings = {"geminiKeys": ["k"], "mode": "health"}
        util_mod.write_json(util_mod.SETTINGS_PATH, self.settings)
        self.ledger = ru.ledger_path(self.td)
        self.calls = []
        self.folder = os.path.join(self.td, "영상", "건강창고", "2026-12-25_1000_테스트")
        self._make_episode(self.folder)
        self._write_history()

    def _restore(self):
        util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT = self.old

    def _make_episode(self, folder, batch=True):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "본편.mp4"), "wb") as f:
            f.write(b"0" * 2048)
        with open(os.path.join(folder, "쇼츠_예고편.mp4"), "wb") as f:
            f.write(b"0" * 1024)
        with open(os.path.join(folder, "썸네일.png"), "wb") as f:
            f.write(b"\x89PNG" + b"0" * 64)
        util_mod.write_json(os.path.join(folder, "메타.json"), {
            "title": "5060 신장 혈관 망치는 식습관 5가지",
            "titles": ["5060 신장 혈관 망치는 식습관 5가지", "국물 vs 건더기"],
            "mode": "health", "preset": "squat",
            "description": "국물 섭취를 줄이면 신장 부담이 줄어듭니다.\n\n[안내] AI 합성 안내",
            "hashtags": ["#알고보면TV", "#신장건강"], "tags": ["신장건강", "혈관건강"],
            "pinned_comment": "1. 국물\n2. 단백질\n3. 물\n4. 절임\n5. 가공육\n\n몇 번이 제일 헷갈리셨나요?",
            "duration": 775, "created": "2026-12-25 11:49",
        })
        util_mod.write_json(os.path.join(folder, "검수보고.json"), {
            "version": "2.3.41", "title": "5060 신장 혈관 망치는 식습관 5가지",
            "mode": "health", "folder": folder, "video": "본편.mp4",
            "shorts": "쇼츠_예고편.mp4", "thumbnail": "썸네일.png",
            "upload": {"status": "skipped", "reason": "내 PC에만 저장"},
            "duration": 775, "created": "2026-12-25 11:49:15",
        })

    def _write_history(self, rows=None, name="제작이력.json"):
        if rows is None:
            rows = [{"title": "5060 신장 혈관 망치는 식습관 5가지", "input": "식습관",
                     "folder": self.folder, "videoId": "", "shortsId": "", "action": "local",
                     "privacy": "", "publishAt": "", "duration": 775, "batch": TASK_ID,
                     "channelId": "algobomyeon", "axis": "health",
                     "created": "2026-12-25 11:49:15"}]
        util_mod.write_json(os.path.join(self.td, name), rows)

    # -- mock 유튜브 연결
    def _fns(self, connected=True, state="ok", token="TOKEN-ALGO",
             tok_channel=None, token_err=None, upload_result=None):
        if tok_channel is None:
            tok_channel = {"id": ALGO_ID, "title": "알고보면 TV"}

        def status_fn(mode, ch_arg):
            self.calls.append(("status", mode, ch_arg))
            return {"connected": connected, "state": state,
                    "tokenPresent": state != "none",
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

        ups = []

        def upload_fn(result, action, publish_at, log, tok, mode, comment):
            self.calls.append(("upload", action, publish_at, tok, mode, comment))
            ups.append(result)
            if callable(upload_result):
                return upload_result(result, action, publish_at, log, tok, mode, comment)
            if upload_result is not None:
                return upload_result
            return {"status": "done", "action": action, "videoId": "VID123",
                    "url": "https://youtu.be/VID123", "privacy": "unlisted" if action == "unlisted" else action,
                    "publishAt": publish_at or "", "thumbnail": True,
                    "title": result.get("title"),
                    "shorts": {"videoId": "SH123", "url": "https://youtu.be/SH123"},
                    "comment": {"commentId": "C1", "posted": True},
                    "mode": mode}

        self.uploaded = ups
        return dict(settings=util_mod.load_settings(), base=self.td, ledger_path_=self.ledger,
                    status_fn=status_fn, token_fn=token_fn, token_reader=token_reader,
                    upload_fn=upload_fn)

    # -- 성공
    def test_success_unlisted(self):
        res = ru.run(_cmd(), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "uploaded")
        self.assertEqual(res["videoId"], "VID123")
        self.assertEqual(res["shortsId"], "SH123")
        self.assertIn("https://youtu.be/VID123", res["message"])
        self.assertIn("업로드 완료", res["message"])
        # 업로더에 전달된 값
        up = [c for c in self.calls if c[0] == "upload"][0]
        self.assertEqual(up[1:], ("unlisted", "", "TOKEN-ALGO", "health", True))
        result = self.uploaded[0]
        self.assertEqual(result["video"], "본편.mp4")
        self.assertEqual(result["shorts"], "쇼츠_예고편.mp4")
        self.assertEqual(result["thumbnail"], "썸네일.png")
        self.assertIn("신장", result["titles"][0])
        self.assertIn("국물", result["pinnedComment"])
        self.assertEqual(result["folder"], self.folder)
        self.assertEqual(result["mode"], "health")
        # 1호 승계 채널은 ch_arg ""
        self.assertIn(("status", "health", ""), self.calls)
        self.assertIn(("token", "health", ""), self.calls)
        # 원장 · 제작이력 · 채널 upload_history
        led = ru.load_ledger(self.ledger)
        self.assertEqual(led[TASK_ID]["videoId"], "VID123")
        self.assertEqual(led[TASK_ID]["shortsId"], "SH123")
        self.assertEqual(led[TASK_ID]["channelId"], "algobomyeon")
        rows = util_mod.read_json(os.path.join(self.td, "제작이력.json"), [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["videoId"], "VID123")
        self.assertEqual(rows[0]["shortsId"], "SH123")
        self.assertEqual(rows[0]["uploadedBy"], "remote_upload")
        self.assertEqual(rows[0]["privacy"], "unlisted")
        prof = ch_mod.resolve(util_mod.load_settings(), "algobomyeon")
        uh = prof.get("upload_history") or []
        self.assertEqual(len(uh), 1)
        self.assertEqual(uh[0]["videoId"], "VID123")
        self.assertEqual(uh[0]["shortsId"], "SH123")

    def test_public_and_schedule_actions(self):
        res = ru.run(_cmd(publishMode="public"), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual([c for c in self.calls if c[0] == "upload"][0][1], "public")

        os.remove(self.ledger)
        self._write_history()
        res = ru.run(_cmd(id="u2", publishMode="youtube_schedule",
                          publishAt="2026-12-27T10:00:00+09:00"),
                     **self._fns(connected=True))
        self.assertTrue(res["ok"], res)
        up = [c for c in self.calls if c[0] == "upload"][-1]
        self.assertEqual(up[1], "scheduled")
        self.assertEqual(up[2], "2026-12-27T10:00:00+09:00")

    def test_shorts_and_comment_off(self):
        res = ru.run(_cmd(shorts=False, comment=False), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.uploaded[0]["shorts"], "")
        up = [c for c in self.calls if c[0] == "upload"][0]
        self.assertFalse(up[5])

    # -- 안전 가드
    def test_upload_false_never_uploads(self):
        res = ru.run(_cmd(upload=False), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_not_allowed")
        self.assertEqual(self.uploaded, [])

    def test_missing_video_blocked(self):
        os.remove(os.path.join(self.folder, "본편.mp4"))
        res = ru.run(_cmd(), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertIn("본편 MP4", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_missing_meta_blocked(self):
        os.remove(os.path.join(self.folder, "메타.json"))
        res = ru.run(_cmd(), **self._fns())
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertIn("메타.json", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_missing_thumbnail_blocked(self):
        os.remove(os.path.join(self.folder, "썸네일.png"))
        rep = util_mod.read_json(os.path.join(self.folder, "검수보고.json"), {})
        rep["thumbnail"] = ""
        util_mod.write_json(os.path.join(self.folder, "검수보고.json"), rep)
        res = ru.run(_cmd(), **self._fns())
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertIn("썸네일", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_folder_missing_blocked(self):
        shutil.rmtree(self.folder)
        res = ru.run(_cmd(), **self._fns())
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertEqual(self.uploaded, [])

    def test_task_not_found(self):
        res = ru.run(_cmd(taskId="auto261225-999999-000"), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "task_not_found")
        self.assertEqual(self.uploaded, [])

    def test_channel_not_found(self):
        res = ru.run(_cmd(channelId="nope"), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "channel_not_found")
        self.assertEqual(self.uploaded, [])

    # -- 중복
    def test_duplicate_blocked_by_ledger(self):
        ru.run(_cmd(id="u1"), **self._fns())
        self.assertEqual(len(self.uploaded), 1)
        self.calls.clear()
        res = ru.run(_cmd(id="u2"), **self._fns())
        self.assertTrue(res["ok"])
        self.assertTrue(res["skipped"])
        self.assertEqual(res["code"], "already_uploaded")
        self.assertEqual(res["videoId"], "VID123")
        self.assertIn("already_uploaded", res["message"])
        self.assertEqual(self.uploaded, [], "두 번째는 올리지 않는다")
        self.assertFalse(any(c[0] == "upload" for c in self.calls))

    def test_duplicate_blocked_by_history_video_id(self):
        self._write_history([{"title": "t", "folder": self.folder, "videoId": "OLDV",
                              "shortsId": "", "batch": TASK_ID, "channelId": "algobomyeon",
                              "created": "2026-12-25 11:49:15"}])
        res = ru.run(_cmd(), **self._fns())
        self.assertTrue(res["skipped"])
        self.assertEqual(res["videoId"], "OLDV")
        self.assertEqual(self.uploaded, [])

    def test_force_overrides_duplicate(self):
        self._write_history([{"title": "t", "folder": self.folder, "videoId": "OLDV",
                              "shortsId": "", "batch": TASK_ID, "channelId": "algobomyeon",
                              "created": "2026-12-25 11:49:15"}])
        res = ru.run(_cmd(force=True), **self._fns())
        self.assertTrue(res["ok"])
        self.assertFalse(res.get("skipped"))
        self.assertEqual(res["videoId"], "VID123")
        self.assertEqual(len(self.uploaded), 1)
        rows = util_mod.read_json(os.path.join(self.td, "제작이력.json"), [])
        self.assertEqual(rows[0]["videoId"], "VID123")

    def test_channel_history_file_is_searched(self):
        # 2호 채널 이력 파일에만 있는 작업도 찾는다
        os.remove(os.path.join(self.td, "제작이력.json"))
        self._write_history([{"title": "3편", "folder": self.folder, "videoId": "", "shortsId": "",
                              "batch": "auto261224-184208-965", "channelId": "moneycheck",
                              "created": "2026-12-24 20:08:26"}],
                            name="제작이력_moneycheck.json")
        task = ru.find_task("auto261224-184208-965", base=self.td, settings=util_mod.load_settings())
        self.assertTrue(task["found"])
        self.assertIn("제작이력_moneycheck.json", task["historyPath"])

    # -- OAuth
    def test_oauth_missing_algo(self):
        res = ru.run(_cmd(), **self._fns(connected=False, state="none"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_missing")
        self.assertIn("알고보면 TV", res["error"])
        self.assertIn("youtube_token_health.json", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_oauth_missing_moneycheck_uses_own_token_only(self):
        res = ru.run(_cmd(channelId="moneycheck"), **self._fns(connected=False, state="none"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_missing")
        self.assertIn("머니체크 TV", res["error"])
        self.assertIn("youtube_token_moneycheck.json", res["error"])
        # 지정 채널 인자로만 확인한다 (알고보면 토큰으로 대신 올리지 않음)
        self.assertIn(("status", "health", "moneycheck"), self.calls)
        self.assertNotIn(("status", "health", ""), self.calls)
        self.assertEqual(self.uploaded, [])

    def test_oauth_expired(self):
        res = ru.run(_cmd(), **self._fns(connected=False, state="expired"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_expired")
        self.assertIn("만료", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_oauth_channel_mismatch(self):
        res = ru.run(_cmd(), **self._fns(tok_channel={"id": "UC_OTHER", "title": "다른 채널"}))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_channel_mismatch")
        self.assertIn("다른 채널", res["error"])
        self.assertEqual(self.uploaded, [])

    def test_oauth_token_failure(self):
        res = ru.run(_cmd(), **self._fns(token_err="invalid_grant"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_token_failed")
        self.assertEqual(self.uploaded, [])

    def test_oauth_token_none(self):
        res = ru.run(_cmd(), **self._fns(token=None))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_token_failed")
        self.assertEqual(self.uploaded, [])

    def test_moneycheck_success_uses_moneycheck_channel_arg(self):
        res = ru.run(_cmd(channelId="moneycheck"), **self._fns(token="TOKEN-MONEY"))
        self.assertTrue(res["ok"], res)
        up = [c for c in self.calls if c[0] == "upload"][0]
        self.assertEqual(up[3], "TOKEN-MONEY")
        self.assertIn(("token", "health", "moneycheck"), self.calls)

    # -- 업로더 실패
    def test_uploader_raises(self):
        def boom(*a, **k):
            raise RuntimeError("유튜브 업로드 한도를 넘었습니다")
        res = ru.run(_cmd(), **self._fns(upload_result=boom))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_failed")
        self.assertIn("한도", res["error"])
        self.assertEqual(ru.load_ledger(self.ledger), {})

    def test_uploader_not_done(self):
        res = ru.run(_cmd(), **self._fns(upload_result={"status": "error", "error": "quota"}))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_failed")
        self.assertIn("quota", res["error"])


# ---------------------------------------------------------------- ③ public 공개 업로드
class PublicActionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2342_pub_")
        self.addCleanup(shutil.rmtree, self.td, True)
        folder = os.path.join(self.td, "ep")
        os.makedirs(folder)
        with open(os.path.join(folder, "본편.mp4"), "wb") as f:
            f.write(b"0" * 64)
        with open(os.path.join(folder, "썸네일.png"), "wb") as f:
            f.write(b"\x89PNG")
        self.result = {"title": "제목", "titles": ["제목"], "mode": "health",
                       "description": "설명 [안내] AI 그림", "hashtags": ["#a"], "tags": ["a"],
                       "folder": folder, "video": "본편.mp4", "shorts": "", "thumbnail": "썸네일.png",
                       "pinned_comment": "체크표", "pinnedComment": "체크표", "duration": 500}

    def test_upload_episode_privacy_by_action(self):
        got = []

        def uploader(path, title, desc, tags=None, privacy="unlisted", publish_at=None,
                     thumbnail_path=None, log=print, token=None):
            got.append({"privacy": privacy, "publish_at": publish_at, "token": token})
            return {"videoId": "V%d" % len(got), "url": "https://youtu.be/V", "privacy": privacy,
                    "publishAt": publish_at or "", "thumbnail": True, "title": title}

        class NoComment(object):
            def __call__(self, *a, **k):
                return {"commentId": "C"}

        out = auto_mod.upload_episode(self.result, "public", None, log=lambda *_: None,
                                      uploader=uploader, commenter=NoComment(), token="T")
        self.assertEqual(out["status"], "done")
        self.assertEqual(got[-1]["privacy"], "public")
        self.assertIsNone(got[-1]["publish_at"])
        self.assertEqual(got[-1]["token"], "T")

        out = auto_mod.upload_episode(self.result, "unlisted", None, log=lambda *_: None,
                                      uploader=uploader, commenter=NoComment())
        self.assertEqual(got[-1]["privacy"], "unlisted")

        out = auto_mod.upload_episode(self.result, "scheduled", "2026-12-27T10:00:00+09:00",
                                      log=lambda *_: None, uploader=uploader, commenter=NoComment())
        self.assertEqual(got[-1]["privacy"], "private")
        self.assertEqual(got[-1]["publish_at"], "2026-12-27T10:00:00+09:00")

    def test_auto_action_public_supported(self):
        self.assertEqual(auto_mod.clamp_action("public"), "public")
        self.assertIn("public", auto_mod.ACTIONS)
        plan = auto_mod.plan_batch(1, "public")
        self.assertEqual(plan["action"], "public")
        self.assertEqual(plan["slots"], [""])
        self.assertEqual(plan["label"], auto_mod.ACTION_LABEL["public"])


# ---------------------------------------------------------------- ④ poll_once 연동
class PollIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2342_poll_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.seen = os.path.join(self.td, ".remote_seen.json")
        rc._reset_state_for_tests()
        self.addCleanup(rc._reset_state_for_tests)
        self.logs = []

    def _payload(self, **kw):
        raw = {"id": "2026-12-25-upload-ep4", "kind": "upload_task", "approved": True,
               "taskId": TASK_ID, "publishMode": "youtube_unlisted", "upload": True,
               "channelId": "algobomyeon", "minVersion": "2.3.42", "oneShot": True}
        raw.update(kw)
        return json.dumps({"approved": True, "commands": [raw]}, ensure_ascii=False)

    def test_min_version_gate_keeps_unseen(self):
        out = None
        with mock.patch.object(rc, "fetch", return_value=(self._payload(), "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.41"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=self.seen,
                               execute=lambda c: self.fail("낮은 버전에서 실행하면 안 된다"),
                               log=self.logs.append)
        self.assertEqual(out["status"], "ignored")
        self.assertFalse(rc.is_seen({"id": "2026-12-25-upload-ep4"}, self.seen))
        self.assertEqual(rc.status(path=self.seen)["lastResult"], "ignored")
        self.assertIn("2.3.42", rc.status(path=self.seen)["lastMessage"])

    def test_run_records_upload_message_and_detail(self):
        res = {"ok": True, "code": "uploaded", "videoId": "VID123", "shortsId": "SH123",
               "url": "https://youtu.be/VID123", "batchId": TASK_ID,
               "topics": ["https://youtu.be/VID123"],
               "message": "업로드 완료 · https://youtu.be/VID123 · unlisted"}
        with mock.patch.object(rc, "fetch", return_value=(self._payload(), "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.42"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=self.seen,
                               execute=lambda c: res, log=self.logs.append)
        self.assertEqual(out["status"], "ran")
        st = rc.status(path=self.seen)
        self.assertEqual(st["lastResult"], "ran")
        self.assertEqual(st["lastMessage"], res["message"])
        info = rc.load_seen(self.seen)["2026-12-25-upload-ep4"]
        self.assertEqual(info["status"], "done")
        self.assertEqual(info["detail"]["videoId"], "VID123")
        self.assertEqual(info["detail"]["shortsId"], "SH123")
        self.assertEqual(info["detail"]["code"], "uploaded")

    def test_skipped_records_skipped(self):
        res = {"ok": True, "skipped": True, "code": "already_uploaded", "videoId": "VID123",
               "url": "https://youtu.be/VID123", "batchId": TASK_ID, "topics": ["https://youtu.be/VID123"],
               "message": "already_uploaded — 이미 업로드된 작업입니다"}
        with mock.patch.object(rc, "fetch", return_value=(self._payload(), "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.42"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=self.seen,
                               execute=lambda c: res, log=self.logs.append)
        self.assertEqual(out["status"], "skipped")
        info = rc.load_seen(self.seen)["2026-12-25-upload-ep4"]
        self.assertEqual(info["status"], "skipped")
        self.assertTrue(info["detail"]["skipped"])
        st = rc.status(path=self.seen)
        self.assertEqual(st["lastResult"], "skipped")
        self.assertIn("already_uploaded", st["lastMessage"])

    def test_failure_records_code_in_last_message(self):
        res = {"ok": False, "code": "oauth_missing",
               "error": "oauth_missing — '머니체크 TV' 유튜브 OAuth 토큰이 없습니다 (youtube_token_moneycheck.json)."}
        with mock.patch.object(rc, "fetch", return_value=(self._payload(), "")), \
                mock.patch.object(rc, "app_version", return_value="2.3.42"):
            out = rc.poll_once(url="http://x/remote_cmd.json", seen_path_=self.seen,
                               execute=lambda c: res, log=self.logs.append)
        self.assertEqual(out["status"], "failed")
        st = rc.status(path=self.seen)
        self.assertEqual(st["lastResult"], "failed")
        self.assertIn("oauth_missing", st["lastMessage"])
        self.assertIn("oauth_missing", st["lastError"])
        self.assertEqual(rc.load_seen(self.seen)["2026-12-25-upload-ep4"]["status"], "failed")

    def test_set_progress_updates_last_message(self):
        rc._set(lastResult="running", current="📤 원격 업로드", lastMessage="실행 중")
        rc.set_progress("업로드 40% (10/26MB)")
        st = rc.status()
        self.assertEqual(st["lastResult"], "running")
        self.assertEqual(st["lastMessage"], "업로드 40% (10/26MB)")
        self.assertEqual(st["current"], "📤 원격 업로드")
        rc.set_progress("x" * 400)
        self.assertEqual(len(rc.status()["lastMessage"]), 200)


# ---------------------------------------------------------------- ⑤ 서버 배선
class ServerWiringTest(unittest.TestCase):
    def _server(self, tmp, settings=None):
        spec = importlib.util.spec_from_file_location("srv_v2342", os.path.join(ROOT, "서버.py"))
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
        import py_compile
        for name in ("서버.py", "build_release.py", "engine/remote_upload.py",
                     "engine/remote_cmd.py", "engine/auto.py", "engine/updater.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)

    def test_server_executes_upload_task_with_mock_youtube(self):
        td = tempfile.mkdtemp(prefix="hm2342_srv_")
        self.addCleanup(shutil.rmtree, td, True)
        srv = self._server(td)
        folder = os.path.join(td, "영상", "건강창고", "2026-12-25_1000_테스트")
        os.makedirs(folder)
        for n, data in (("본편.mp4", b"0" * 512), ("쇼츠_예고편.mp4", b"0" * 256),
                        ("썸네일.png", b"\x89PNG" + b"0" * 32)):
            with open(os.path.join(folder, n), "wb") as f:
                f.write(data)
        util_mod.write_json(os.path.join(folder, "메타.json"), {
            "title": "5060 신장 혈관 망치는 식습관 5가지", "titles": ["5060 신장 혈관 망치는 식습관 5가지"],
            "mode": "health", "description": "설명 [안내] AI 그림", "hashtags": ["#a"], "tags": ["a"],
            "pinned_comment": "체크표", "duration": 775})
        util_mod.write_json(os.path.join(folder, "검수보고.json"),
                            {"video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
                             "thumbnail": "썸네일.png", "mode": "health"})
        util_mod.write_json(os.path.join(td, "제작이력.json"), [
            {"title": "5060 신장 혈관 망치는 식습관 5가지", "folder": folder, "videoId": "",
             "shortsId": "", "batch": TASK_ID, "channelId": "algobomyeon",
             "action": "local", "created": "2026-12-25 11:49:15"}])

        calls = []

        def fake_status(mode, channel=None):
            calls.append(("status", mode, channel))
            return {"connected": True, "state": "ok", "tokenPresent": True}

        def fake_token(mode, channel=None):
            calls.append(("bearer", mode, channel))
            return "TOKEN"

        def fake_reader(mode, channel=None):
            calls.append(("load_token", mode, channel))
            return {"channel": {"id": ALGO_ID, "title": "알고보면 TV"}}

        def fake_upload(result, action, publish_at, log=print, token=None, comment=True,
                        mode=None, **kw):
            calls.append(("upload_episode", action, publish_at, token, mode, comment,
                          result.get("video"), result.get("shorts")))
            return {"status": "done", "action": action, "videoId": "VID999",
                    "url": "https://youtu.be/VID999", "privacy": "unlisted",
                    "publishAt": "", "thumbnail": True, "title": result.get("title"),
                    "shorts": {"videoId": "SH999", "url": "https://youtu.be/SH999"},
                    "comment": {"commentId": "C1"}, "mode": mode}

        with mock.patch.object(srv.yt_mod, "status", side_effect=fake_status), \
                mock.patch.object(srv.yt_mod, "_bearer", side_effect=fake_token), \
                mock.patch.object(srv.yt_mod, "load_token", side_effect=fake_reader), \
                mock.patch.object(srv.auto_mod, "upload_episode", side_effect=fake_upload), \
                mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
            res = srv._remote_execute(_cmd())

        self.assertTrue(res.get("ok"), res)
        self.assertEqual(res.get("videoId"), "VID999")
        self.assertEqual(res.get("shortsId"), "SH999")
        self.assertIn("https://youtu.be/VID999", res.get("message"))
        up = [c for c in calls if c[0] == "upload_episode"][0]
        self.assertEqual(up[1:6], ("unlisted", "", "TOKEN", "health", True))
        self.assertEqual((up[6], up[7]), ("본편.mp4", "쇼츠_예고편.mp4"))
        self.assertIn(("status", "health", None), calls)
        self.assertIn(("bearer", "health", None), calls)
        self.assertTrue(os.path.isfile(os.path.join(td, ".remote_uploads.json")))
        rows = util_mod.read_json(os.path.join(td, "제작이력.json"), [])
        self.assertEqual(rows[0]["videoId"], "VID999")

        # 같은 taskId 를 다시 보내면 건너뛴다 (upload_episode 추가 호출 없음)
        with mock.patch.object(srv.yt_mod, "status", side_effect=fake_status), \
                mock.patch.object(srv.yt_mod, "_bearer", side_effect=fake_token), \
                mock.patch.object(srv.yt_mod, "load_token", side_effect=fake_reader), \
                mock.patch.object(srv.auto_mod, "upload_episode", side_effect=fake_upload), \
                mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
            res2 = srv._remote_execute(_cmd(id="2026-12-25-upload-ep4-again"))
        self.assertTrue(res2.get("skipped"))
        self.assertEqual(len([c for c in calls if c[0] == "upload_episode"]), 1)

    def test_server_upload_guard_and_busy(self):
        td = tempfile.mkdtemp(prefix="hm2342_srv2_")
        self.addCleanup(shutil.rmtree, td, True)
        srv = self._server(td)
        with mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
            res = srv._remote_execute(_cmd(upload=False))
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("code"), "upload_not_allowed")

        srv.RUNNING["id"] = "auto-x"
        old = srv.RUNNING["id"]
        try:
            with mock.patch.object(srv, "_hb_event", lambda *a, **k: None):
                res = srv._remote_execute(_cmd(id="u-busy"))
            self.assertFalse(res.get("ok"))
            self.assertTrue(res.get("retry"))
        finally:
            srv.RUNNING["id"] = None

    def test_server_branches_upload_task(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("def _remote_upload_task(cmd):", src)
        self.assertIn('if kind == "upload_task":', src)
        self.assertIn("from engine import remote_upload as ru_mod", src)
        self.assertIn("remote_mod.set_progress(msg)", src)
        self.assertIn("auto_mod.upload_episode(result, action, publish_at", src)

    def test_ledger_and_tokens_protected(self):
        with open(os.path.join(ROOT, "build_release.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn(".remote_uploads.json", src)
        with open(os.path.join(ROOT, "engine/updater.py"), encoding="utf-8") as f:
            upd = f.read()
        self.assertIn(".remote_uploads.json", upd)
        from engine import updater as upd_mod
        self.assertTrue(upd_mod._is_protected(".remote_uploads.json"))
        spec = importlib.util.spec_from_file_location("br_2342", os.path.join(ROOT, "build_release.py"))
        br = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(br)
        self.assertFalse(br.wanted(".remote_uploads.json", ".remote_uploads.json"))
        self.assertFalse(br.wanted("youtube_token_moneycheck.json", "youtube_token_moneycheck.json"))
        self.assertFalse(br.wanted("client_secrets_moneycheck.json", "client_secrets_moneycheck.json"))
        self.assertTrue(br.wanted("engine/remote_upload.py", "remote_upload.py"))


# ---------------------------------------------------------------- ⑥ 버전 · README
class VersionReadmeTest(unittest.TestCase):
    def test_version_and_readme(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 42))
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.42 자세히", readme)
        self.assertIn("upload_task", readme)
        self.assertIn("## v2.3.41 자세히", readme)
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zipFallback"])
        self.assertEqual(len(v["sha256"]), 64)
        self.assertIn("v" + version_mod.VERSION, v["notes"])


if __name__ == "__main__":
    unittest.main()
