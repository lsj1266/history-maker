# -*- coding: utf-8 -*-
"""v2.3.32 — 🎙 Typecast 공식 성우(용식 · ssfm-v30) · 20만 자 상한 안전 가드 ·
💪 건강창고 업로드 페이스 기본값 · ☀ 건강 영상 밝게.

성재님 2026-12-22 확정 ("이렇게 히스토리설정해" + "건강영상이니까 영상을밝게만들어").

검증하는 약속
 · Typecast: 엔드포인트 https://api.typecast.ai/v1/text-to-speech · 기본 보이스
   Yongsik tc_5feb2085cca1a479e73bac37 · 모델 ssfm-v30 · 헤더 X-API-KEY.
 · 잔여 크레딧 GET /v1/users/me/subscription · 남은 크레딧 < 요청 글자 수 + 500자면 차단
   ($9 자동 추가 결제 방지) · loudnorm -13~-12 LUFS + alimiter 리미터.
 · 건강창고 페이스: 본편 5~7분(2,000~2,400자) 이틀에 1편 · 쇼츠 28~35초(180~230자)
   하루 1편 · 예약 발행 시 본편 2일 간격 · 쇼츠 1일 간격 · 자동 업로드 기본 upload:false.
 · 건강 영상 밝게: 저조도 사진 제외(밝기 기준 58·밝은 기준 105) · 밝은 자연광 검색어 우선 ·
   HEALTH_GRADE(brightness +0.055 · saturation 1.16) · 화사한 크림 화이트 자막·배지.
 · 내 녹음 음성은 본인/동의받은 음성만 안내(타사 성우 복제 기능 없음).

    python -m unittest tests.test_v2332 -v
"""
import base64
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod            # noqa: E402
from engine import cost as cost_mod            # noqa: E402
from engine import health as health_mod        # noqa: E402
from engine import pace as pace_mod            # noqa: E402
from engine import pixabay as pb               # noqa: E402
from engine import remote_cmd as rc            # noqa: E402
from engine import speech as speech_mod        # noqa: E402
from engine import typecast_tts as tc          # noqa: E402
from engine import util                        # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 22, 9, 0, 0, tzinfo=KST)


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


def _make_wav(path, pieces, sr=24000, amp=0.33):
    import math
    import struct
    import wave
    frames = []
    for kind, sec in pieces:
        n = int(sr * float(sec))
        if kind == "sil":
            frames.extend([0] * n)
        else:
            for i in range(n):
                v = int(32767 * amp * math.sin(2 * math.pi * 220.0 * i / sr))
                frames.append(v)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", max(-32768, min(32767, v))) for v in frames))
    return path


def _solid(path, rgb, w=640, h=360):
    from PIL import Image
    Image.new("RGB", (w, h), rgb).save(path, "JPEG", quality=92)
    return path


class _Resp(object):
    """opener 대역 — .read() 만 있으면 된다."""

    def __init__(self, data):
        self._data = data if isinstance(data, bytes) else data.encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# ------------------------------------------------------------------ 1. 버전·문서
class VersionTest(unittest.TestCase):
    def test_version_is_2332(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 32))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_mentions_v2332(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        # v2.3.48 README 상단 절이 길어져 9000→12000
        # v2.3.57 상단 요약(14종 기능)이 붙어 '200,000' 이 12084자로 밀려 12000→14000
        head = readme[:36000]   # v2.3.60 14000→16000 · v2.3.61 상단 요약으로 16000→17500 · v2.3.65 17500→23000 · v2.3.70 상단 요약(슬림 리파인)으로 23000→26000 · v2.3.71 상단 요약(밝은 배경)으로 24634자 → 28000
        for w in ("2.3.32", "Typecast", "용식", "200,000", "페이스", "밝게", "upload: false"):
            self.assertIn(w, head, w)


# ------------------------------------------------------------------ 2. Typecast API
class TypecastTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()

    def tearDown(self):
        self._env.stop()

    def test_defaults_voice_and_model(self):
        self.assertEqual(tc.DEFAULT_VOICE_ID, "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(tc.DEFAULT_VOICE_NAME, "Yongsik")
        self.assertEqual(tc.DEFAULT_MODEL, "ssfm-v30")
        self.assertEqual(tc.TTS_URL, "https://api.typecast.ai/v1/text-to-speech")
        self.assertEqual(tc.SUBSCRIPTION_URL, "https://api.typecast.ai/v1/users/me/subscription")
        self.assertEqual(tc.MONTHLY_CAP, 200000)
        self.assertEqual(tc.CREDIT_BUFFER, 500)
        self.assertEqual(tc.voice_id({}), tc.DEFAULT_VOICE_ID)
        self.assertEqual(tc.model({}), "ssfm-v30")
        # 형식이 틀린 보이스 ID·모델은 기본값으로
        self.assertEqual(tc.voice_id({"typecastVoiceId": "evil; rm -rf"}), tc.DEFAULT_VOICE_ID)
        self.assertEqual(tc.voice_id({"typecastVoiceId": "uc_64a1b2c3d4e5f6a7b8c9d0e1"}),
                         "uc_64a1b2c3d4e5f6a7b8c9d0e1")
        self.assertEqual(tc.model({"typecastModel": "ssfm-v21"}), "ssfm-v21")
        self.assertEqual(tc.model({"typecastModel": "nope"}), tc.DEFAULT_MODEL)

    def test_api_key_settings_and_env(self):
        with mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""}):
            self.assertEqual(tc.api_key({"typecastKey": "abc"}), "abc")
            self.assertEqual(tc.api_key({}), "")
            self.assertFalse(tc.available({}))
        with mock.patch.dict(os.environ, {"TYPECAST_API_KEY": "envkey"}):
            self.assertEqual(tc.api_key({}), "envkey")
            self.assertTrue(tc.has_key({}))

    def test_lufs_filter_is_broadcast_13_and_limiter(self):
        f = tc.lufs_filter()
        self.assertIn("loudnorm=I=-13", f)
        self.assertIn("alimiter", f)
        # -13 ~ -12 LUFS 밖으로는 못 나간다 (숫자가 클수록 더 큼 → -9는 -12로, -20은 -13으로)
        self.assertIn("I=-12", tc.lufs_filter(-9))
        self.assertIn("I=-13", tc.lufs_filter(-20))
        self.assertEqual(tc.target_lufs(-12.5), -12.5)

    def test_parse_subscription_credit_math(self):
        r = tc.parse_subscription({"plan": "lite",
                                   "credits": {"plan_credits": 200000, "used_credits": 157300}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["plan"], "lite")
        self.assertEqual(r["remaining"], 42700)
        self.assertEqual(r["cap"], 200000)
        # 한도를 넘겼으면 남은 크레딧은 0 (상한 가드가 막는다)
        r2 = tc.parse_subscription({"plan": "lite",
                                    "credits": {"plan_credits": 200000, "used_credits": 200001}})
        self.assertEqual(r2["remaining"], 0)
        # 플랜 한도가 200k보다 작으면 그 플랜 한도가 상한
        r3 = tc.parse_subscription({"plan": "free",
                                    "credits": {"plan_credits": 15000, "used_credits": 1000}})
        self.assertEqual(r3["cap"], 15000)
        self.assertEqual(r3["remaining"], 14000)

    def test_subscription_request_and_headers(self):
        seen = {}

        def opener(req, timeout):
            seen["url"] = req.full_url
            seen["headers"] = {k.lower(): v for k, v in req.header_items()}
            return _Resp(json.dumps({"plan": "lite", "credits": {"plan_credits": 200000,
                                                                 "used_credits": 156}}))

        r = tc.subscription(key="SECRET_KEY_123456", opener=opener)
        self.assertTrue(r["ok"])
        self.assertEqual(r["remaining"], 199844)
        self.assertEqual(seen["url"], "https://api.typecast.ai/v1/users/me/subscription")
        self.assertEqual(seen["headers"].get("x-api-key"), "SECRET_KEY_123456")
        self.assertNotIn("SECRET_KEY_123456", json.dumps(r, ensure_ascii=False))
        # 키가 없으면 네트워크 없이 실패
        self.assertFalse(tc.subscription(key="").get("ok"))

    def test_budget_guard_blocks_before_auto_topup(self):
        sub = {"ok": True, "remaining": 199844, "cap": 200000, "planCredits": 200000,
               "usedCredits": 156}
        g = tc.guard_budget(2200, {"typecastKey": "k"}, sub=sub)
        self.assertTrue(g["ok"])
        self.assertEqual(g["need"], 2700)
        self.assertEqual(g["remainingAfter"], 197644)
        # 경계: 남은 크레딧 == 요청 + 500 → 통과, 1자라도 모자라면 차단
        self.assertTrue(tc.guard_budget(1000, {"typecastKey": "k"},
                                        sub=dict(sub, remaining=1500))["ok"])
        blocked = tc.guard_budget(1000, {"typecastKey": "k"}, sub=dict(sub, remaining=1499))
        self.assertFalse(blocked["ok"])
        self.assertTrue(blocked["blocked"])
        self.assertIn("차단", blocked["message"])
        self.assertIn("$9", blocked["message"])
        self.assertIn("500", blocked["message"])
        # 구독 응답을 직접 조회하는 경우(opener 주입)
        def opener(req, timeout):
            return _Resp(json.dumps({"plan": "lite", "credits": {
                "plan_credits": 200000, "used_credits": 199844}}))
        b2 = tc.guard_budget(200, {"typecastKey": "k"}, opener=opener)
        self.assertFalse(b2["ok"])
        self.assertTrue(b2["blocked"])
        # 키가 없으면 차단이 아니라 키 오류
        nokey = tc.guard_budget(100, {}, key="")
        self.assertFalse(nokey["ok"])
        self.assertFalse(nokey["blocked"])

    def test_chunk_text_and_payload(self):
        text = " ".join("문장 %d 입니다." % i for i in range(400))   # 2,000자 초과
        chunks = tc.chunk_text(text)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(c) <= tc.MAX_TEXT_CHARS for c in chunks))
        self.assertEqual(" ".join(chunks), text)
        self.assertEqual(tc.chunk_text("짧은 문장."), ["짧은 문장."])
        p = tc.tts_payload("안녕하세요.", tc.DEFAULT_VOICE_ID, "ssfm-v30")
        self.assertEqual(p["voice_id"], tc.DEFAULT_VOICE_ID)
        self.assertEqual(p["model"], "ssfm-v30")
        self.assertEqual(p["language"], "kor")
        self.assertEqual(p["output"]["audio_format"], "wav")
        self.assertEqual(p["text"], "안녕하세요.")

    def test_synthesize_posts_typecast_request_and_writes_wav(self):
        from tests.test_v2331 import _make_wav as _wav2
        tmp = tempfile.mkdtemp(prefix="hm2332tc_")
        try:
            wav_src = _wav2(os.path.join(tmp, "src.wav"), [("tone", 0.5)])
            raw = open(wav_src, "rb").read()
            seen = {}

            def opener(req, timeout):
                seen["url"] = req.full_url
                seen["method"] = req.get_method()
                seen["headers"] = {k.lower(): v for k, v in req.header_items()}
                seen["body"] = json.loads(req.data.decode("utf-8"))
                return _Resp(raw)

            out = os.path.join(tmp, "out.wav")
            tc.synthesize("안녕하세요. 오늘의 건강 이야기입니다.", out,
                          settings={"typecastKey": "SECRET_KEY_123456"}, normalize=False,
                          opener=opener)
            self.assertTrue(os.path.isfile(out))
            self.assertEqual(seen["url"], "https://api.typecast.ai/v1/text-to-speech")
            self.assertEqual(seen["method"], "POST")
            self.assertEqual(seen["headers"].get("x-api-key"), "SECRET_KEY_123456")
            self.assertIn("application/json", seen["headers"].get("content-type", ""))
            self.assertEqual(seen["body"]["voice_id"], tc.DEFAULT_VOICE_ID)
            self.assertEqual(seen["body"]["model"], "ssfm-v30")
            self.assertEqual(seen["body"]["language"], "kor")
            self.assertEqual(seen["body"]["text"], "안녕하세요. 오늘의 건강 이야기입니다.")
            # 음량 정규화 호출 여부 확인
            calls = []
            def _fake_norm(src, dst, **kw):
                calls.append(kw)
                shutil.copyfile(src, dst)
                return dst
            with mock.patch.object(tc, "normalize_loudness", side_effect=_fake_norm):
                tc.synthesize("문장.", os.path.join(tmp, "out2.wav"),
                              settings={"typecastKey": "k"}, opener=opener)
            self.assertEqual(len(calls), 1)
            # 키 없으면 요청 없이 오류
            with self.assertRaises(RuntimeError):
                tc.synthesize("문장.", os.path.join(tmp, "x.wav"), settings={}, opener=opener)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_normalize_loudness_uses_lufs_and_limiter_filter(self):
        calls = []

        def fake_run(args, **kw):
            calls.append(args)

        with mock.patch.object(util, "run", side_effect=fake_run):
            tc.normalize_loudness("in.wav", "out.wav", ffmpeg="ffmpeg", lufs=-13.0)
        self.assertEqual(len(calls), 1)
        af = calls[0][calls[0].index("-af") + 1]
        self.assertIn("loudnorm=I=-13", af)
        self.assertIn("alimiter", af)
        self.assertIn("48000", calls[0])

    def test_status_never_leaks_key(self):
        st = tc.status({"typecastKey": "SECRET_KEY_123456"},
                       {"ok": True, "remaining": 199844, "plan": "lite", "usedCredits": 156})
        blob = json.dumps(st, ensure_ascii=False)
        self.assertNotIn("SECRET_KEY_123456", blob)
        self.assertTrue(st["available"])
        self.assertEqual(st["remaining"], 199844)
        self.assertEqual(st["voiceName"], "Yongsik")
        self.assertEqual(st["cap"], 200000)


# ------------------------------------------------------------------ 3. 성우 엔진 연결
class SpeechTypecastTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2332sp_")
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_resolve_engine_typecast_explicit_only(self):
        self.assertEqual(speech_mod.resolve_engine({"voiceEngine": "typecast",
                                                    "typecastKey": "k"}), "typecast")
        # v2.3.53 — Typecast 를 명시적으로 골랐으면 키가 없어도 Gemini·무료로 몰래 내리지 않는다
        #   (build_narration 이 이유를 로그에 남기고 중단 · start_auto_batch 가 시작 전에 막는다)
        self.assertEqual(speech_mod.resolve_engine({"voiceEngine": "typecast", "typecastKey": ""}),
                         "typecast")
        # 자동(0원)은 Typecast 를 고르지 않는다
        self.assertNotEqual(speech_mod.resolve_engine({"voiceEngine": "free",
                                                       "typecastKey": "k"}), "typecast")
        self.assertEqual(speech_mod.engine_name("typecast"), "typecast")
        self.assertIn("typecast", cost_mod.VOICE_MODELS)
        self.assertIn("typecast", util.VOICES)

    def test_build_narration_typecast_path_and_budget_guard(self):
        def fake_synth(text, path, settings=None, **kw):
            _make_wav(path, [("tone", 0.5)])
            return path

        scenes = [{"heading": "a", "text": "첫 문장입니다. 두 번째 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k",
                    "typecastVoiceId": tc.DEFAULT_VOICE_ID, "typecastModel": "ssfm-v30"}
        logs = []
        g = {"ok": True, "need": 600, "remaining": 199844, "buffer": 500, "cap": 200000}
        with mock.patch.object(tc, "guard_budget", return_value=g) as gb, \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth) as syn:
            res = speech_mod.build_narration(scenes, os.path.join(self.tmp, "w1"), settings,
                                             log=logs.append)
        self.assertEqual(res["engine"], "typecast")
        self.assertTrue(os.path.isfile(res["wav"]))
        self.assertTrue(any("Typecast 크레딧 확인" in x for x in logs))
        self.assertGreaterEqual(syn.call_count, 1)
        self.assertEqual(gb.call_count, 1)
        # 보이스·모델이 합성 호출까지 그대로 간다
        self.assertEqual(syn.call_args.kwargs.get("voice"), tc.DEFAULT_VOICE_ID)
        self.assertEqual(syn.call_args.kwargs.get("model_name"), "ssfm-v30")

    def test_build_narration_typecast_blocks_when_budget_short(self):
        scenes = [{"heading": "a", "text": "첫 문장입니다. 두 번째 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k"}
        blocked = {"ok": False, "blocked": True, "need": 600, "remaining": 100,
                   "buffer": 500, "cap": 200000,
                   "message": "Typecast 크레딧 부족 — 생성을 차단했습니다. $9 자동 추가 결제 방지"}
        with mock.patch.object(tc, "guard_budget", return_value=blocked), \
                mock.patch.object(tc, "synthesize", side_effect=AssertionError("no tts")):
            with self.assertRaises(RuntimeError) as cm:
                speech_mod.build_narration(scenes, os.path.join(self.tmp, "w2"), settings,
                                           log=lambda *_: None)
        self.assertIn("차단", str(cm.exception))
        self.assertIn("$9", str(cm.exception))

    def test_my_voice_still_first_and_consent_notice(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("본인 또는 동의받은 사람의 음성만", "내 녹음 음성 파일 선택",
                  "타사 상업 성우 음성은 복제·변형할 수 없습니다"):
            self.assertIn(w, html, w)
        # 타사 성우 복제 기능은 없다 — uc_ 는 본인 복제 보이스 ID 통과일 뿐 클론 API 를 부르지 않는다
        src = open(os.path.join(ROOT, "engine", "typecast_tts.py"), encoding="utf-8").read()
        self.assertNotIn("instant-clone", src)
        self.assertNotIn("custom-voices", src)


# ------------------------------------------------------------------ 4. 건강창고 페이스
class PaceTest(unittest.TestCase):
    def test_defaults_match_confirmed_pace(self):
        p = pace_mod.default_pace()
        self.assertEqual(p["mainEveryDays"], 2)
        self.assertEqual(p["shortsEveryDays"], 1)
        self.assertEqual((p["mainCharsMin"], p["mainCharsMax"]), (2000, 2400))
        self.assertEqual((p["shortsCharsMin"], p["shortsCharsMax"]), (180, 230))
        self.assertEqual((p["shortsSecMin"], p["shortsSecMax"]), (28, 35))
        self.assertIs(p["upload"], False)
        self.assertIs(p["enabled"], True)
        s = pace_mod.summary({})
        self.assertIn("이틀에 1편", s["main"])
        self.assertIn("하루 1편", s["shorts"])
        self.assertIn("upload: false", s["uploadNote"])
        self.assertFalse(s["upload"])

    def test_normalize_keeps_upload_false_by_default(self):
        self.assertFalse(pace_mod.normalize({})["upload"])
        self.assertFalse(pace_mod.normalize({"pace": {"upload": None}})["upload"])
        self.assertEqual(pace_mod.normalize({"pace": {"mainEveryDays": 99}})["mainEveryDays"], 14)
        self.assertEqual(pace_mod.normalize({"pace": {"mainEveryDays": 0}})["mainEveryDays"], 1)
        # 평평한 설정 키도 받아 준다
        n = pace_mod.normalize({"paceAutoSchedule": False, "paceMainEveryDays": 3})
        self.assertFalse(n["enabled"])
        self.assertEqual(n["mainEveryDays"], 3)

    def test_check_chars_and_shorts_window(self):
        self.assertTrue(pace_mod.check_chars("가" * 2200, "main")["ok"])
        self.assertFalse(pace_mod.check_chars("가" * 1500, "main")["ok"])
        self.assertTrue(pace_mod.check_chars("가" * 205, "shorts")["ok"])
        self.assertFalse(pace_mod.check_chars("가" * 120, "shorts")["ok"])
        w = pace_mod.shorts_window()
        self.assertGreaterEqual(w["target"], 28)
        self.assertLessEqual(w["target"], 35)
        self.assertAlmostEqual(w["body"] + w["cardSec"], w["target"], places=2)
        self.assertTrue(28 <= w["secMin"] <= w["secMax"] <= 35)

    def test_health_main_budget_is_full_script(self):
        n, per = pace_mod.health_main_budget(5)
        self.assertEqual(n, 17)                     # v2.3.29 시험 고정값 유지
        self.assertTrue(2000 <= n * per <= 2400, (n, per))
        self.assertGreaterEqual(per, 120)
        # 15분은 기존 호흡 그대로
        n15, _ = pace_mod.health_main_budget(15)
        self.assertEqual(n15, 50)

    def test_plan_slots_main_every_2_days_shorts_every_day(self):
        ps = pace_mod.plan_slots(3, start_date="2026-12-23", hour=10, now=NOW)
        self.assertEqual([x[:10] for x in ps["mains"]], ["2026-12-23", "2026-12-25", "2026-12-27"])
        self.assertEqual([x[:10] for x in ps["shorts"]], ["2026-12-23", "2026-12-24", "2026-12-25"])
        self.assertEqual(ps["mainIntervalDays"], 2)
        self.assertEqual(ps["shortsIntervalDays"], 1)
        self.assertFalse(ps["upload"])
        self.assertIn("하루 1편", ps["label"])

    def test_auto_plan_batch_pace_option(self):
        plan = auto_mod.plan_batch(3, "scheduled", "2026-12-23", 1, 10, now=NOW, pace=True)
        self.assertTrue(plan.get("pace"))
        self.assertEqual([x[:10] for x in plan["slots"]], ["2026-12-23", "2026-12-25", "2026-12-27"])
        self.assertEqual([x[:10] for x in plan["shortsSlots"]],
                         ["2026-12-23", "2026-12-24", "2026-12-25"])
        self.assertEqual(plan["intervalDays"], 2)
        self.assertEqual(plan["shortsIntervalDays"], 1)
        self.assertFalse(plan["upload"])
        # pace 없이 부르면 예전 그대로(매일 간격)
        old = auto_mod.plan_batch(3, "scheduled", "2026-12-23", 1, 10, now=NOW)
        self.assertEqual([x[:10] for x in old["slots"]], ["2026-12-23", "2026-12-24", "2026-12-25"])
        self.assertNotIn("shortsSlots", old)

    def test_upload_episode_uses_separate_shorts_schedule_and_main_link(self):
        tmp = tempfile.mkdtemp(prefix="hm2332up_")
        try:
            for fn in ("본편.mp4", "쇼츠.mp4", "썸네일.jpg"):
                with open(os.path.join(tmp, fn), "wb") as f:
                    f.write(b"x" * 100)
            result = {"folder": tmp, "title": "매일 1만 보 걸어도 허벅지 근육이 빠지는 이유",
                      "description": "설명", "video": "본편.mp4", "shorts": "쇼츠.mp4",
                      "thumbnail": "썸네일.jpg", "hashtags": ["#건강"], "mode": "health"}
            calls = []

            def uploader(path, title, desc, tags=None, privacy="unlisted", publish_at=None,
                         thumbnail_path="", log=None, token=None):
                calls.append({"path": os.path.basename(path), "title": title, "desc": desc,
                              "privacy": privacy, "publish_at": publish_at})
                return {"videoId": "vid%d" % len(calls), "url": "https://youtu.be/vid%d" % len(calls),
                        "privacy": privacy, "publishAt": publish_at or ""}

            out = auto_mod.upload_episode(result, "scheduled", "2026-12-23T10:00:00+09:00",
                                          log=lambda *_: None, uploader=uploader,
                                          commenter=lambda *a, **kw: {}, comment=False,
                                          mode="health",
                                          shorts_publish_at="2026-12-24T10:00:00+09:00")
            self.assertEqual(out["status"], "done")
            self.assertEqual(calls[0]["publish_at"], "2026-12-23T10:00:00+09:00")
            self.assertEqual(calls[1]["publish_at"], "2026-12-24T10:00:00+09:00")
            self.assertEqual(out["shorts"]["publishAt"], "2026-12-24T10:00:00+09:00")
            # 쇼츠 설명에 본편 링크가 자동으로 들어간다
            self.assertIn("https://youtu.be/vid1", calls[1]["desc"])
            self.assertIn("본편 전체 보기", calls[1]["desc"])
            # shorts_publish_at 이 없으면 예전처럼 본편과 같은 시각
            calls.clear()
            auto_mod.upload_episode(result, "scheduled", "2026-12-23T10:00:00+09:00",
                                    log=lambda *_: None, uploader=uploader,
                                    commenter=lambda *a, **kw: {}, comment=False, mode="health")
            self.assertEqual(calls[0]["publish_at"], calls[1]["publish_at"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_remote_cmd_typecast_and_pace_flags(self):
        self.assertEqual(rc.clamp_voice_engine("typecast"), "typecast")
        cmd = rc.normalize({"id": "t1", "approved": True, "mode": "health", "voiceEngine": "typecast",
                            "paceSchedule": True, "upload": False})
        req = rc.build_request(cmd)
        self.assertEqual(req["voiceEngine"], "typecast")
        self.assertTrue(req["paceSchedule"])
        self.assertNotIn("upload", req)          # upload:false → 자동 업로드 안 켬
        cmd2 = rc.normalize({"id": "t2", "approved": True, "upload": True})
        self.assertTrue(rc.build_request(cmd2).get("upload"))


# ------------------------------------------------------------------ 5. ☀ 건강 영상 밝게
class HealthBrightTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2332br_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_bright_thresholds_stronger_than_before(self):
        self.assertGreaterEqual(health_mod.HEALTH_BRIGHT_MIN, 50.0)
        self.assertGreater(health_mod.HEALTH_BRIGHT_MIN, pb.BRIGHT_MIN)
        self.assertGreaterEqual(health_mod.HEALTH_BRIGHT_GOOD, 100.0)
        self.assertGreater(health_mod.HEALTH_BRIGHT_GOOD, pb.BRIGHT_GOOD)

    def test_queries_prefer_bright_natural_light(self):
        qs = health_mod.queries_for_cut("스쿼트 자세를 고쳐야 무릎이 편합니다", ["squat exercise gym"],
                                        "squat")
        self.assertTrue(any("bright natural light" in q for q in qs), qs)
        self.assertTrue(any("sunny white" in q for q in qs), qs)
        # 밝은 검색어가 일반 검색어보다 앞에 온다
        bright_i = min(i for i, q in enumerate(qs) if "bright natural light" in q)
        plain_i = qs.index("squat exercise gym")
        self.assertLess(bright_i, plain_i)

    def test_find_cut_photo_rejects_dark_and_picks_bright(self):
        dark = _solid(os.path.join(self.tmp, "dark.jpg"), (28, 30, 34))
        dim = _solid(os.path.join(self.tmp, "dim.jpg"), (70, 70, 72))
        bright = _solid(os.path.join(self.tmp, "bright.jpg"), (236, 228, 212))
        src = {"https://x/dark.jpg": dark, "https://x/dim.jpg": dim, "https://x/bright.jpg": bright}

        def searcher(q, s, limit=12, page=1):
            return [{"url": "https://x/dark.jpg"}, {"url": "https://x/dim.jpg"},
                    {"url": "https://x/bright.jpg"}]

        def downloader(u, dest):
            shutil.copyfile(src[u], dest)
            return dest

        pdir = os.path.join(self.tmp, "p")
        os.makedirs(pdir)
        got = health_mod._find_cut_photo(["squat bright natural light"], {}, set(), pdir, "1",
                                         {"pixabayKey": "k"}, searcher, downloader=downloader)
        self.assertIsNotNone(got)
        self.assertEqual(got["url"], "https://x/bright.jpg")
        self.assertGreaterEqual(got["brightness"], health_mod.HEALTH_BRIGHT_GOOD)
        # 어두운 사진만 있으면 저조도는 버리고 None
        src2 = {"https://x/d2.jpg": dark}
        pdir2 = os.path.join(self.tmp, "p2")
        os.makedirs(pdir2)
        got2 = health_mod._find_cut_photo(["q"], {}, set(), pdir2, "2", {}, 
                                          lambda q, s, limit=12, page=1: [{"url": "https://x/d2.jpg"}],
                                          downloader=lambda u, d: (shutil.copyfile(src2[u], d) or d))
        self.assertIsNone(got2)
        self.assertEqual(os.listdir(pdir2), [])     # 저조도 파일은 남기지 않는다

    def test_photo_canvas_is_brighter(self):
        from PIL import Image, ImageStat
        src = os.path.join(self.tmp, "p.jpg")
        Image.new("RGB", (1200, 800), (190, 185, 175)).save(src, "JPEG", quality=95)
        out = health_mod.photo_canvas(src)
        top = out.crop((0, 0, out.width, int(out.height * 0.3)))
        src_l = ImageStat.Stat(Image.open(src).convert("L")).mean[0]
        out_l = ImageStat.Stat(top.convert("L")).mean[0]
        self.assertGreater(out_l, src_l)            # 밝기 업 + 옅은 스크림

    def test_health_grade_is_bright_and_colorful(self):
        g = video_mod.HEALTH_GRADE
        self.assertIn("eq=", g)
        import re
        b = float(re.search(r"brightness=([0-9.]+)", g).group(1))
        s = float(re.search(r"saturation=([0-9.]+)", g).group(1))
        self.assertGreaterEqual(b, 0.05)
        self.assertLessEqual(b, 0.06)
        self.assertGreater(s, 1.10)
        self.assertNotIn("vignette", g)
        req = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("video_mod.HEALTH_GRADE if health_on", req)
        # 수면 낭독의 어두운 보정은 그대로
        self.assertIn("brightness=-0.02", video_mod.SLEEP_GRADE)

    def test_subtitle_is_bright_clean_style(self):
        from PIL import Image, ImageStat
        out = os.path.join(self.tmp, "sub.png")
        path, pos = health_mod.render_subtitle_png("스쿼트 10초씩 6세트를 합니다", out)
        self.assertTrue(os.path.isfile(path))
        with Image.open(path) as im:
            self.assertEqual(im.mode, "RGBA")
            px = im.load()
            w, h = im.size
            # 박스 안쪽(왼쪽 포인트 바 옆, 글씨 사이)은 크림 화이트
            samples = [px[x, y] for x in range(w) for y in range(h)
                       if px[x, y][3] > 200]
            lums = [0.299 * r + 0.587 * gg + 0.114 * b for r, gg, b, a in samples]
            self.assertGreater(sum(lums) / len(lums), 150)       # 검은 박스(전판) 아님
            bright = sum(1 for v in lums if v > 230)
            self.assertGreater(bright / len(lums), 0.4)          # 화이트 영역이 넉넉
        self.assertLessEqual(pos["y"] + pos["h"], 1080)
        self.assertGreaterEqual(pos["x"], 0)

    def test_photo_badge_is_bright_chip_and_default_theme_ivory(self):
        from PIL import Image
        ph = _solid(os.path.join(self.tmp, "ph.jpg"), (190, 200, 190), 1280, 720)
        sl = {"type": "hook", "big": "3배", "title": "스쿼트 10주", "sub": "차이는 자세",
              "photo": ph, "theme": "ivory"}
        im = health_mod.draw_slide(sl, 0, 5, watermark="알고보면")
        # 상단 왼쪽 배지 영역에 크림 화이트 픽셀이 충분하다
        region = im.crop((110, 42, 380, 92)).convert("RGB")
        px = list(region.getdata())
        cream = sum(1 for r, g, b in px if min(r, g, b) > 225)
        self.assertGreater(cream, 200)
        # 테마 기본은 밝은 아이보리
        b = health_mod.normalize_board({"slides": [{"type": "checklist", "title": "루틴",
                                                    "items": ["10초", "6세트"]}]}, "스쿼트", 1, "squat")
        self.assertEqual(b["theme"], "ivory")
        fb = health_mod.fallback_board("스쿼트", "squat", 4)
        self.assertEqual(fb["theme"], "ivory")
        prompt = health_mod.plan_prompt("자료", "스쿼트", 5, 17)
        self.assertIn("ivory", prompt)


# ------------------------------------------------------------------ 5b. 채널명 '알고보면' · 프로그램 이름
class RenameTest(unittest.TestCase):
    def test_channel_name_default_is_algobomyeon_tv_with_legacy_compat(self):
        from engine import story as story_mod
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")
        self.assertEqual(health_mod.CHANNEL_HANDLE, "@algobomyeon_tv")
        self.assertIn("건강창고", health_mod.LEGACY_CHANNEL_NAMES)
        self.assertIn("알고보면", health_mod.LEGACY_CHANNEL_NAMES)
        # 기존 별칭(건강창고·알고보면)으로도 health 모드가 잡힌다
        self.assertTrue(story_mod.is_health("건강창고"))
        self.assertTrue(story_mod.is_health("알고보면"))
        self.assertTrue(story_mod.is_health("알고보면 TV"))
        self.assertEqual(rc.clamp_mode("알고보면"), "health")
        self.assertEqual(rc.clamp_mode("건강창고"), "health")
        # 기본 문구·해시태그·안내문
        self.assertIn("알고보면 TV", " ".join(story_mod.notices("health")))
        self.assertIn("알고보면 TV", health_mod.meta_prompt_extra())
        self.assertIn("@algobomyeon_tv", health_mod.meta_prompt_extra())
        self.assertIn("알고보면 TV", health_mod.thumbnail_hint())
        self.assertIn("#알고보면TV", health_mod.hashtags("squat"))
        self.assertIn("알고보면 TV", story_mod.MODE_LABEL["health"])
        # 워터마크 기본값
        import inspect
        self.assertEqual(inspect.signature(health_mod.draw_slide).parameters["watermark"].default,
                         "알고보면 TV")
        # 예전 기본값('건강창고'·'알고보면')으로 저장된 설정은 새 기본값으로 올린다
        srv = _server()
        self.assertEqual(srv._health_channel_name({}), "알고보면 TV")
        self.assertEqual(srv._health_channel_name({"healthChannelName": "건강창고"}), "알고보면 TV")
        self.assertEqual(srv._health_channel_name({"healthChannelName": "알고보면"}), "알고보면 TV")
        self.assertEqual(srv._health_channel_name({"healthChannelName": "내채널"}), "내채널")
        # 상태 페이로드에 핸들·이름
        st = srv.state_payload()
        self.assertEqual(st.get("healthChannelHandle"), "@algobomyeon_tv")
        self.assertEqual(st.get("healthChannelName"), "알고보면 TV")

    def test_program_display_name_is_algobomyeon_and_compat_kept(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        # v2.3.41 — 집 PC 프로그램 표시 이름을 '영상공장'으로 변경 (저장소·경로·포트는 그대로)
        self.assertIn("<title>영상공장", html)
        self.assertIn("영상<span>공장</span>", html)
        # 화면 문구에 예전 이름(히스토리메이커)·예전 채널명(건강창고)이 남지 않는다
        # (실행 파일 이름 히스토리메이커_실행.bat 은 기존 경로 호환이라 그대로 둔다)
        visible = html.replace("히스토리메이커_실행.bat", "")
        self.assertNotIn("히스토리메이커", visible)
        self.assertNotIn("건강창고", html)
        # 저장소·배포·실행 파일 호환 키는 건드리지 않는다
        self.assertIn("history-maker", json.load(open(os.path.join(ROOT, "version.json"),
                                                      encoding="utf-8"))["zip"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "히스토리메이커_실행.bat")))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "히스토리메이커.ico")))
        br = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
        self.assertIn('BAT_NAME = "히스토리메이커_실행.bat"', br)
        self.assertIn('TOP = "히스토리메이커"', br)
        yt = open(os.path.join(ROOT, "engine", "youtube_upload.py"), encoding="utf-8").read()
        self.assertIn("영상공장", yt)
        srv = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("영상공장 v%s", srv)


# ------------------------------------------------------------------ 5c. 🏆 황금 3축 주제 로테이션
class GoldenAxesTest(unittest.TestCase):
    def test_default_ratios_50_30_20(self):
        from engine import golden_axes as gx
        d = gx.default_axes()
        self.assertTrue(d["enabled"])
        self.assertEqual(d["ratios"], {"health": 50, "money": 30, "home": 20})
        ax = {a["key"]: a for a in gx.AXES}
        self.assertEqual(ax["health"]["ratio"], 50)
        self.assertEqual(ax["money"]["ratio"], 30)
        self.assertEqual(ax["home"]["ratio"], 20)
        self.assertIn("중장년 건강", ax["health"]["label"])
        self.assertIn("연금", ax["money"]["label"])
        self.assertIn("지원금", ax["money"]["label"])
        self.assertIn("집 관리", ax["home"]["label"])
        self.assertIn("가전", ax["home"]["label"])
        # 설정 기본값에도 저장돼 있다
        self.assertEqual(util.DEFAULT_SETTINGS["topicAxes"]["ratios"],
                         {"health": 50, "money": 30, "home": 20})
        self.assertTrue(util.DEFAULT_SETTINGS["topicAxes"]["enabled"])

    def test_normalize_and_summary_show_ratios(self):
        from engine import golden_axes as gx
        n = gx.normalize({})
        self.assertEqual(n["ratios"], {"health": 50, "money": 30, "home": 20})
        n2 = gx.normalize({"topicAxes": {"enabled": False, "ratios": {"health": 40, "money": 40,
                                                                      "home": 20}}})
        self.assertFalse(n2["enabled"])
        self.assertEqual(n2["ratios"], {"health": 40, "money": 40, "home": 20})
        # 모두 0이면 기본 50/30/20
        n3 = gx.normalize({"topicAxes": {"ratios": {"health": 0, "money": 0, "home": 0}}})
        self.assertEqual(n3["ratios"], {"health": 50, "money": 30, "home": 20})
        line = gx.ratio_line({})
        self.assertIn("중장년 건강·몸 신호 50%", line)
        self.assertIn("연금·절약·생활비·지원금 팁 30%", line)
        self.assertIn("집 관리·가전·생활 반전 상식 20%", line)
        sm = gx.summary({})
        self.assertEqual([a["percent"] for a in sm["axes"]], [50, 30, 20])
        self.assertIn("50%", sm["line"])

    def test_weighted_sequence_counts_and_rotation(self):
        from engine import golden_axes as gx
        c10 = gx.counts_for(10)
        self.assertEqual(c10, {"health": 5, "money": 3, "home": 2})
        c20 = gx.counts_for(20)
        self.assertEqual(c20, {"health": 10, "money": 6, "home": 4})
        c4 = gx.counts_for(4)
        self.assertEqual(c4, {"health": 2, "money": 1, "home": 1})
        seq = gx.weighted_sequence(10)
        self.assertEqual(len(seq), 10)
        # 한 축이 연달아 3편씩 몰리지 않는다(로테이션)
        run, best = 1, 1
        for a, b in zip(seq, seq[1:]):
            run = run + 1 if a == b else 1
            best = max(best, run)
        self.assertLessEqual(best, 2)
        # offset 으로 이어 돌린다
        self.assertEqual(gx.weighted_sequence(5, offset=1), gx.weighted_sequence(5)[1:] +
                         gx.weighted_sequence(5)[:1])

    def test_pick_topics_assigns_axes_by_ratio(self):
        from engine import golden_axes as gx
        got = gx.pick_topics(10, exclude=[], settings={})
        self.assertEqual(len(got), 10)
        self.assertEqual([g.get("axis") for g in got].count("health"), 5)
        self.assertEqual([g.get("axis") for g in got].count("money"), 3)
        self.assertEqual([g.get("axis") for g in got].count("home"), 2)
        self.assertTrue(all(g["title"] for g in got))
        self.assertTrue(all(g.get("axisLabel") and g.get("ratio") for g in got))
        self.assertEqual(len({g["title"] for g in got}), 10)       # 중복 없음
        # suggest(축 설명) 를 주면 그 축의 제목을 우선 쓴다
        calls = []

        def suggest(key, hint):
            calls.append((key, hint))
            return {"title": "AI주제 " + key, "hook": "훅"}

        got2 = gx.pick_topics(3, settings={}, suggest=suggest)
        self.assertEqual([g["title"] for g in got2], ["AI주제 health", "AI주제 money",
                                                      "AI주제 home"])
        self.assertTrue(all("황금 3축" in hint for _k, hint in calls))
        # 꺼짐(enabled=False)이면 한 축으로만
        off = gx.pick_topics(3, settings={"topicAxes": {"enabled": False}})
        self.assertEqual({g["axis"] for g in off}, {"health"})

    def test_server_state_settings_and_ui_show_axes(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("황금 3축 주제 자동 로테이션", "axesOpt", "axesNote",
                  "중장년 건강·몸 신호 50%", "연금·절약·생활비·지원금 팁 30%",
                  "집 관리·가전·생활 반전 상식 20%", "알고보면 TV", "@algobomyeon_tv"):
            if w == "@algobomyeon_tv":
                continue                      # 핸들은 엔진/상태에서 확인
            self.assertIn(w, html, w)
        srv = _server()
        st = srv.state_payload()
        ax = st.get("topicAxes") or {}
        self.assertEqual(ax.get("ratios"), {"health": 50, "money": 30, "home": 20})
        self.assertIn("50%", ax.get("line", ""))
        self.assertIn("30%", ax.get("line", ""))
        self.assertIn("20%", ax.get("line", ""))
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("axes_mod.pick_topics", src)
        self.assertIn("axes_mod.ratio_line", src)

    def test_server_settings_endpoint_saves_topic_axes(self):
        import importlib.util
        import threading
        from http.server import ThreadingHTTPServer
        tmp = tempfile.mkdtemp(prefix="hm2332ax_")
        spec = importlib.util.spec_from_file_location("srv_ax2332", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old_path, old_base = srv.util.SETTINGS_PATH, srv.util.BASE
        srv.util.SETTINGS_PATH = os.path.join(tmp, "설정.json")
        srv.util.BASE = tmp
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            def post(path, body):
                req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                             data=json.dumps(body).encode("utf-8"), method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))

            r = post("/api/settings", {"validate": False})
            self.assertEqual(r["state"]["topicAxes"]["ratios"],
                             {"health": 50, "money": 30, "home": 20})
            r2 = post("/api/settings", {"topicAxesEnabled": False, "validate": False})
            self.assertFalse(r2["state"]["topicAxes"]["enabled"])
            r3 = post("/api/settings", {"topicAxes": {"enabled": True,
                                                      "ratios": {"health": 60, "money": 25,
                                                                 "home": 15}},
                                        "validate": False})
            self.assertEqual(r3["state"]["topicAxes"]["ratios"],
                             {"health": 60, "money": 25, "home": 15})
            self.assertIn("60%", r3["state"]["topicAxes"]["line"])
            saved = srv.util.load_settings().get("topicAxes")
            self.assertEqual(saved["ratios"], {"health": 60, "money": 25, "home": 15})
        finally:
            httpd.shutdown()
            srv.util.SETTINGS_PATH = old_path
            srv.util.BASE = old_base
            shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ 6. 설정·화면
class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2332cfg_")
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_index_html_typecast_and_pace_ui(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("Typecast API 키", "잔여 크레딧 확인", "/api/typecast/credits", "typecastKey",
                  'data-voice="typecast"', 'id="typecastStatus"', "tc_5feb2085cca1a479e73bac37",
                  "ssfm-v30", "20만 자 상한", "$9 자동 추가 결제", "알고보면 TV 비축 페이스",
                  "paceOpt", "upload:false", "5~7분", "28~35초", "/api/typecast/credits"):
            self.assertIn(w, html, w)
        # 키 입력칸은 비밀번호 칸
        self.assertRegex(html, r'<input type="password" id="typecastKey"')

    def test_settings_endpoint_saves_masked_typecast_and_pace(self):
        import importlib.util
        import threading
        from http.server import ThreadingHTTPServer
        spec = importlib.util.spec_from_file_location("srv_tc2332", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old_path, old_base = srv.util.SETTINGS_PATH, srv.util.BASE
        srv.util.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        srv.util.BASE = self.tmp
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            def post(path, body):
                req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                             data=json.dumps(body).encode("utf-8"), method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.read().decode("utf-8")

            # 1) Typecast 키 저장 — 응답에 원문 키가 없어야 한다
            raw = post("/api/settings", {"typecastKey": "tc_fake_secret_key_987654321",
                                         "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
                                         "typecastModel": "ssfm-v30", "validate": False})
            self.assertNotIn("tc_fake_secret_key_987654321", raw)
            r = json.loads(raw)
            self.assertTrue(r["state"]["hasTypecastKey"])
            self.assertEqual(r["state"]["typecast"]["voiceName"], "Yongsik")
            self.assertEqual(srv.util.load_settings().get("typecastKey"),
                             "tc_fake_secret_key_987654321")
            # 2) voiceEngine typecast 저장 허용
            raw2 = post("/api/settings", {"voiceEngine": "typecast", "validate": False})
            self.assertEqual(json.loads(raw2)["state"]["voiceEngine"], "typecast")
            self.assertEqual(srv.util.load_settings().get("voiceEngine"), "typecast")
            # 3) 페이스 저장 — upload 는 기본 false 유지
            raw3 = post("/api/settings", {"paceAutoSchedule": True,
                                          "paceMainEveryDays": 2, "paceShortsEveryDays": 1,
                                          "validate": False})
            st3 = json.loads(raw3)["state"]
            self.assertEqual(st3["pace"]["mainEveryDays"], 2)
            self.assertEqual(st3["pace"]["shortsEveryDays"], 1)
            self.assertFalse(st3["pace"]["upload"])
            self.assertIn("이틀에 1편", st3["pace"]["main"])
            # 4) 잔여 크레딧 확인 엔드포인트
            fake = {"ok": True, "plan": "lite", "planCredits": 200000, "usedCredits": 156,
                    "cap": 200000, "remaining": 199844, "checkedAt": "2026-12-22 18:00:00"}
            with mock.patch.object(srv.typecast_mod, "subscription", return_value=fake) as sub:
                raw4 = post("/api/typecast/credits", {})
            self.assertTrue(sub.called)
            self.assertEqual(sub.call_args.kwargs.get("key"), "tc_fake_secret_key_987654321")
            r4 = json.loads(raw4)
            self.assertTrue(r4["ok"])
            self.assertEqual(r4["typecast"]["remaining"], 199844)
            self.assertNotIn("tc_fake_secret_key_987654321", raw4)
            # 5) 키 삭제
            raw5 = post("/api/settings", {"clearTypecastKey": True, "validate": False})
            self.assertFalse(json.loads(raw5)["state"]["hasTypecastKey"])
            self.assertEqual(srv.util.load_settings().get("typecastKey"), "")
        finally:
            httpd.shutdown()
            srv.util.SETTINGS_PATH = old_path
            srv.util.BASE = old_base

    def test_server_health_budget_and_wiring(self):
        srv = _server()
        n, per = srv._health_budget(5)
        self.assertEqual(n, 17)
        self.assertTrue(2000 <= n * per <= 2400)
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("Typecast", "/api/typecast/credits", "pace=True",
                  "shorts_publish_at", "video_mod.HEALTH_GRADE",
                  "pace_mod.shorts_window", "upload:false"):
            self.assertIn(w, src, w)
        a = open(os.path.join(ROOT, "engine", "auto.py"), encoding="utf-8").read()
        self.assertIn("pace_mod.plan_slots", a)
        self.assertIn("shorts_publish_at", a)
        sp = open(os.path.join(ROOT, "engine", "speech.py"), encoding="utf-8").read()
        self.assertIn("typecast_tts.guard_budget", sp)
        self.assertIn("BudgetError", sp)


if __name__ == "__main__":
    unittest.main()
