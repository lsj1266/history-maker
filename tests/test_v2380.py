# -*- coding: utf-8 -*-
"""v2.3.80 — 📤 시니어 사연(story) → 1호 알고보면 TV 업로드 토큰 슬롯 수리 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2380 -v

배경
  2026-12-31 07:35 집 PC v2.3.79 가 upload_task(auto261231-012400-301 · channelId algobomyeon ·
  publishMode public)를 받고 `oauth_missing — '알고보면 TV' 유튜브 OAuth 토큰이 없습니다
  (youtube_token_story.json)` 로 멈췄다.
  · 1호 알고보면 TV 는 승계 채널(inherit_mode_tokens=True)이라 토큰을 채널 인자 "" 로 찾고,
    그때 작업 mode 의 슬롯 파일(story → youtube_token_story.json)을 본다.
  · 그런데 알고보면 TV OAuth 는 12-23 연결 당시 health 슬롯(youtube_token_health.json)에 있고,
    story 슬롯은 한 번도 연결된 적이 없다.
  · v2.3.78~79 에서 1호를 시니어 사연(story)으로 전환한 뒤 upload_task·auto_batch·수동 업로드가
    모두 같은 슬롯 불일치로 막힌다.

수리 규칙 (v2.3.80)
  · story(현대 인생사연)는 1호 알고보면 TV 로 올린다 → 전용 story 슬롯이 없으면
    MODE_TOKEN_FALLBACK[story] = health → youtube_token_health.json 을 그대로 쓴다.
  · 전용 youtube_token_story.json 이 따로 연결돼 있으면 그 파일을 우선한다(기존 1:1 슬롯 유지).
  · 전용 토큰 파일을 가진 채널(머니체크 TV·3호 인생사연 라디오 등)은 이 폴백을 쓰지 않는다(폴백 없음).
  · 결과적으로 upload_task(재렌더 없음)·auto_batch·수동 업로드가 같은 토큰을 찾는다.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import remote_cmd as rc              # noqa: E402
from engine import remote_upload as ru           # noqa: E402
from engine import story as story_mod            # noqa: E402
from engine import util as util_mod              # noqa: E402
from engine import version as version_mod        # noqa: E402
from engine import youtube_upload as yt_mod      # noqa: E402

ALGO_ID = "UCDzu0AlMNMF4VlOR70bCafA"
TASK_ID = "auto261231-012400-301"
HEALTH_FILE = "youtube_token_health.json"
STORY_FILE = "youtube_token_story.json"


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _health_token(access="HEALTH-AT"):
    return {"access_token": access, "refresh_token": "HEALTH-RT",
            "expires_at": time.time() + 3600, "scope": yt_mod.COMMENT_SCOPE,
            "channel": {"id": ALGO_ID, "title": "알고보면 TV"},
            "connected_at": "2026-12-23 20:39 KST"}


class _Base(unittest.TestCase):
    """util.BASE 를 임시 폴더로 바꿔 토큰 파일을 실제로 읽게 한다(네트워크 0)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2380_")
        self.old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        util_mod.BASE = self.tmp
        util_mod.OUTPUT_ROOT = os.path.join(self.tmp, "영상")
        util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "story"})
        yt_mod._VERIFY.clear()
        self.addCleanup(self._restore)

    def _restore(self):
        util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT = self.old
        yt_mod._VERIFY.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_health(self, **kw):
        tok = _health_token(**kw)
        util_mod.write_json(os.path.join(self.tmp, HEALTH_FILE), tok)
        return tok

    def _write_story(self, title="알고보면 TV 스토리 슬롯"):
        tok = {"access_token": "STORY-AT", "refresh_token": "STORY-RT",
               "expires_at": time.time() + 3600, "scope": yt_mod.COMMENT_SCOPE,
               "channel": {"id": ALGO_ID, "title": title}}
        util_mod.write_json(os.path.join(self.tmp, STORY_FILE), tok)
        return tok


# ================================================================ ① 폴백 규칙
class StorySlotFallbackTest(_Base):
    def test_fallback_map_has_story_to_health(self):
        self.assertEqual(story_mod.MODE_TOKEN_FALLBACK.get("story"), "health")
        self.assertEqual(story_mod.MODE_TOKEN_FALLBACK.get("sleep"), "history")
        self.assertEqual(story_mod.MODE_TOKEN_FALLBACK.get("infographic"), "history")
        # health 자신은 다른 슬롯으로 폴백하지 않는다 (역사창고 토큰으로 대신 올리지 않음)
        self.assertNotIn("health", story_mod.MODE_TOKEN_FALLBACK)
        self.assertNotIn("history", story_mod.MODE_TOKEN_FALLBACK)
        self.assertNotIn("essay", story_mod.MODE_TOKEN_FALLBACK)

    def test_mode_token_slots_unchanged(self):
        # 쓰기 슬롯 이름은 그대로(8개 1:1) — 새 story 연결은 youtube_token_story.json 으로 간다
        self.assertEqual(story_mod.MODE_TOKEN["story"], STORY_FILE)
        self.assertEqual(len(set(story_mod.MODE_TOKEN.values())), 8)
        self.assertTrue(yt_mod.token_path("story").endswith(STORY_FILE))

    def test_story_reads_health_when_story_slot_missing(self):
        self._write_health()
        tok = yt_mod.load_token("story")
        self.assertEqual(tok.get("access_token"), "HEALTH-AT")
        self.assertEqual((tok.get("channel") or {}).get("id"), ALGO_ID)
        self.assertTrue(yt_mod.is_connected("story"))
        st = yt_mod.status("story")
        self.assertTrue(st["connected"])
        self.assertTrue(st["canComment"])
        self.assertEqual(st["state"], "ok")
        self.assertEqual(st["tokenFile"], HEALTH_FILE)      # 화면에도 실제 슬롯 파일을 보여 준다
        self.assertEqual(yt_mod._bearer("story"), "HEALTH-AT")

    def test_story_own_token_wins_when_present(self):
        self._write_health()
        self._write_story()
        tok = yt_mod.load_token("story")
        self.assertEqual(tok.get("access_token"), "STORY-AT")
        self.assertEqual(yt_mod.status("story")["tokenFile"], STORY_FILE)

    def test_no_tokens_anywhere_still_missing(self):
        self.assertFalse(yt_mod.is_connected("story"))
        self.assertEqual(yt_mod.load_token("story"), {})
        st = yt_mod.status("story")
        self.assertEqual(st["state"], "none")
        self.assertEqual(st["tokenFile"], STORY_FILE)

    def test_inherit_channel_arg_uses_same_rule(self):
        # 서버·remote_upload 가 channelId algobomyeon 을 그대로 넘겨도 같은 슬롯을 찾는다
        self._write_health()
        tok = yt_mod.load_token("story", channel="algobomyeon")
        self.assertEqual(tok.get("access_token"), "HEALTH-AT")
        self.assertTrue(yt_mod.is_connected("story", channel="algobomyeon"))
        st = yt_mod.status("story", channel="algobomyeon")
        self.assertTrue(st["connected"])
        self.assertEqual(st["tokenFile"], HEALTH_FILE)
        self.assertEqual(yt_mod._bearer("story", channel="algobomyeon"), "HEALTH-AT")

    def test_other_channels_never_fall_back(self):
        # 머니체크 TV · 3호 인생사연 라디오는 자기 토큰 파일만 본다 (알고보면 health 토큰으로 대신 올리지 않음)
        self._write_health()
        for ch in ("moneycheck", "senior_radio"):
            self.assertEqual(yt_mod.load_token("story", channel=ch), {}, ch)
            self.assertFalse(yt_mod.is_connected("story", channel=ch), ch)
        # 다른 모드도 health 로 폴백하지 않는다
        self.assertEqual(yt_mod.load_token("history"), {})
        self.assertEqual(yt_mod.load_token("chart"), {})
        self.assertEqual(yt_mod.load_token("sleep"), {})

    def test_health_mode_itself_unchanged(self):
        self._write_health()
        self.assertEqual(yt_mod.load_token("health").get("access_token"), "HEALTH-AT")
        self.assertTrue(yt_mod.is_connected("health", channel="algobomyeon"))
        st = yt_mod.status("health", channel="algobomyeon")
        self.assertEqual(st["tokenFile"], HEALTH_FILE)

    def test_verify_writes_back_to_slot_read(self):
        # 상태 확인(verify)이 채널 정보를 갱신할 때 새 story 파일을 만들지 않고 읽은 슬롯(health)에 쓴다
        tok = _health_token()
        tok["channel"] = {"id": ALGO_ID, "title": "옛 이름"}
        util_mod.write_json(os.path.join(self.tmp, HEALTH_FILE), tok)
        old_acc, old_info = yt_mod.access_token, yt_mod.channel_info
        yt_mod.access_token = lambda *a, **k: "HEALTH-AT"
        yt_mod.channel_info = lambda *a, **k: {"channel": {"id": ALGO_ID, "title": "알고보면 TV"}}
        try:
            yt_mod.verify("story")
        finally:
            yt_mod.access_token, yt_mod.channel_info = old_acc, old_info
        self.assertFalse(os.path.isfile(os.path.join(self.tmp, STORY_FILE)))
        h = util_mod.read_json(os.path.join(self.tmp, HEALTH_FILE), {})
        self.assertEqual((h.get("channel") or {}).get("id"), ALGO_ID)
        self.assertEqual((h.get("channel") or {}).get("title"), "알고보면 TV")


# ================================================================ ② upload_task (재렌더 없음)
class UploadTaskStoryToAlgoTest(_Base):
    def setUp(self):
        super().setUp()
        self.folder = os.path.join(self.tmp, "영상", "인생사연라디오", "2026-12-31_0124_정년퇴직")
        os.makedirs(self.folder, exist_ok=True)
        with open(os.path.join(self.folder, "본편.mp4"), "wb") as f:
            f.write(b"0" * 4096)
        with open(os.path.join(self.folder, "썸네일.png"), "wb") as f:
            f.write(b"\x89PNG" + b"0" * 64)
        util_mod.write_json(os.path.join(self.folder, "메타.json"), {
            "title": "정년퇴직 후 자식들한테 퇴직금을 나눠주고 나서, 아내가 쓰러진 날",
            "titles": ["정년퇴직 후 자식들한테 퇴직금을 나눠주고 나서, 아내가 쓰러진 날"],
            "mode": "story", "preset": "senior",
            "description": "평생 모은 퇴직금을 나누어 준 날의 사연입니다.",
            "hashtags": ["#인생사연"], "tags": ["인생사연"], "duration": 856,
            "pinned_comment": "여러분이라면 어떻게 하셨을까요?",
        })
        util_mod.write_json(os.path.join(self.folder, "검수보고.json"), {
            "version": "2.3.79", "mode": "story", "folder": self.folder,
            "video": "본편.mp4", "shorts": "", "thumbnail": "썸네일.png",
            "upload": {"status": "skipped", "reason": "내 PC에만 저장"}, "duration": 856,
        })
        # 실제처럼 3호(인생사연 라디오) 채널 이력에 있다 — 업로드만 1호 알고보면 TV(channelId algobomyeon)로 지시
        util_mod.write_json(os.path.join(self.tmp, "제작이력_senior_radio.json"), [{
            "title": "정년퇴직 후 자식들한테 퇴직금을 나눠주고 나서, 아내가 쓰러진 날",
            "input": "정년퇴직", "folder": self.folder, "videoId": "", "shortsId": "",
            "action": "local", "privacy": "", "publishAt": "", "duration": 856,
            "batch": TASK_ID, "channelId": "senior_radio", "preset": "senior",
            "created": "2026-12-31 01:24:00",
        }])
        self.ledger = ru.ledger_path(self.tmp)
        self.calls = []

    def _fns(self, upload_result=None):
        def status_fn(mode, ch_arg):
            self.calls.append(("status", mode, ch_arg))
            return yt_mod.status(mode, channel=ch_arg or None)

        def token_reader(mode, ch_arg):
            self.calls.append(("reader", mode, ch_arg))
            return yt_mod.load_token(mode, channel=ch_arg or None)

        def token_fn(mode, ch_arg):
            self.calls.append(("token", mode, ch_arg))
            return yt_mod._bearer(mode, channel=ch_arg or None)

        def upload_fn(result, action, publish_at, log, tok, mode, comment):
            self.calls.append(("upload", action, tok, mode, comment, result.get("channelId"),
                               result.get("preset")))
            if upload_result is not None:
                return upload_result
            return {"status": "done", "action": action, "videoId": "VID80",
                    "url": "https://youtu.be/VID80", "privacy": "public",
                    "publishAt": "", "thumbnail": True, "title": result.get("title"),
                    "shorts": {}, "comment": {"commentId": "C80", "posted": True}, "mode": mode}

        return dict(settings=util_mod.load_settings(), base=self.tmp, ledger_path_=self.ledger,
                    status_fn=status_fn, token_fn=token_fn, token_reader=token_reader,
                    upload_fn=upload_fn)

    def _cmd(self, **kw):
        raw = {"id": "2026-12-31-algobomyeon-senior-story-15m-public-upload-r2",
               "kind": "upload_task", "approved": True, "taskId": TASK_ID,
               "channelId": "algobomyeon", "publishMode": "public", "upload": True,
               "shorts": False, "comment": True, "minVersion": "2.3.80"}
        raw.update(kw)
        return rc.normalize(raw)

    def test_story_upload_task_succeeds_with_health_slot(self):
        self._write_health()
        res = ru.run(self._cmd(), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "uploaded")
        self.assertEqual(res["videoId"], "VID80")
        self.assertEqual(res["url"], "https://youtu.be/VID80")
        up = [c for c in self.calls if c[0] == "upload"][0]
        self.assertEqual(up[1], "public")              # 공개 업로드
        self.assertEqual(up[2], "HEALTH-AT")           # 알고보면 TV(health) 토큰으로 올린다
        self.assertEqual(up[3], "story")               # 콘텐츠 모드는 story 그대로
        self.assertTrue(up[4])                         # 첫 댓글
        self.assertEqual(up[5], "algobomyeon")         # 채널은 1호 알고보면 TV
        self.assertEqual(up[6], "senior")              # 프리셋 senior 그대로
        self.assertIn(("status", "story", ""), self.calls)   # 승계 채널 인자 "" 그대로(웹툰 채널로 안 감)
        led = ru.load_ledger(self.ledger)
        self.assertEqual(led[TASK_ID]["videoId"], "VID80")
        self.assertEqual(led[TASK_ID]["channelId"], "algobomyeon")
        self.assertEqual(led[TASK_ID]["publishMode"], "public")
        rows = util_mod.read_json(os.path.join(self.tmp, "제작이력_senior_radio.json"), [])
        self.assertEqual(rows[0]["videoId"], "VID80")
        self.assertEqual(rows[0]["privacy"], "public")

    def test_story_upload_task_oauth_missing_names_health_slot(self):
        # 토큰이 하나도 없으면 예전처럼 oauth_missing — 이제는 1호 슬롯(health) 파일명을 알려 준다
        res = ru.run(self._cmd(), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_missing")
        self.assertIn("알고보면 TV", res["error"])
        self.assertIn(HEALTH_FILE, res["error"])
        self.assertNotIn(STORY_FILE, res["error"])
        self.assertEqual([c for c in self.calls if c[0] == "upload"], [])

    def test_story_upload_task_still_checks_channel_identity(self):
        # health 슬롯이 다른 채널 토큰이면 잘못 올리지 않고 멈춘다 (기존 가드 유지)
        tok = _health_token()
        tok["channel"] = {"id": "UC_OTHER", "title": "다른 채널"}
        util_mod.write_json(os.path.join(self.tmp, HEALTH_FILE), tok)
        res = ru.run(self._cmd(), **self._fns())
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_channel_mismatch")
        self.assertEqual([c for c in self.calls if c[0] == "upload"], [])

    def test_story_own_token_still_used_when_connected(self):
        self._write_health()
        self._write_story()
        res = ru.run(self._cmd(), **self._fns())
        self.assertTrue(res["ok"], res)
        up = [c for c in self.calls if c[0] == "upload"][0]
        self.assertEqual(up[2], "STORY-AT")


# ================================================================ ③ auto_batch · 수동 업로드 경로도 같은 규칙
class AutoBatchPathTest(_Base):
    def test_auto_batch_connected_and_token_calls_use_health_slot(self):
        """서버 run_batch 가 쓰는 두 호출을 그대로 재현한다.
        yt_ready = _yt_connected(mode, _ch_id or None)  → is_connected('story', channel='algobomyeon')
        token    = _yt_token(mode, _ch_arg or None)     → _bearer('story')  (승계 채널 _ch_arg="")
        """
        self._write_health()
        self.assertTrue(yt_mod.is_connected("story", channel="algobomyeon"))
        self.assertEqual(yt_mod._bearer("story"), "HEALTH-AT")
        # 앱 /api/upload · start_auto_batch 도 같은 두 함수를 쓴다
        self.assertIn("_yt_token(mode, _ch_arg or None)", _read("서버.py"))
        self.assertIn("_yt_connected(mode, _ch_id or None)", _read("서버.py"))
        self.assertIn("_yt_connected(mode, _chu or None)", _read("서버.py"))
        self.assertIn("_yt_token(mode, _chj_arg or None)", _read("서버.py"))

    def test_no_other_mode_auto_batch_changed(self):
        # 머니체크 TV(health + moneycheck)는 자기 토큰 파일 그대로 — 폴백 없음
        self._write_health()
        self.assertFalse(yt_mod.is_connected("health", channel="moneycheck"))
        self.assertEqual(yt_mod.load_token("health", channel="moneycheck"), {})

    def test_server_source_wiring(self):
        src = _read("engine/youtube_upload.py")
        self.assertIn("def _inherit_channel(channel):", src)
        self.assertIn("if channel and not _inherit_channel(channel):", src)
        self.assertIn("os.path.basename(_token_read_path(mode, channel=channel))", src)
        self.assertIn("save_token(cur, m, keep_path=True, channel=channel)", src)
        st = _read("engine/story.py")
        self.assertIn("MODE_STORY: MODE_HEALTH", st)
        ru_src = _read("engine/remote_upload.py")
        self.assertIn("slot_mode", ru_src)


# ================================================================ ④ 버전 · 문서 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2380_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 80))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("v2.3.80", "youtube_token_story.json", "youtube_token_health.json",
                     "inherit_mode_tokens", "MODE_TOKEN_FALLBACK", "upload_task", "0원"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("## v2.3.80 자세히", readme)
        self.assertIn("v2.3.80 (2026-12-31)", readme)
        self.assertIn("youtube_token_story.json", readme)


if __name__ == "__main__":
    unittest.main()
