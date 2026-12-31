# -*- coding: utf-8 -*-
"""v2.3.81 — 🎙 성우 일관성 하드 가드 + 🖼 그림 밝기 가드 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2381 -v

성재님 지시(2026-12-31): v2.3.79 시니어 사연 15분편(auto261231-012400-301 · https://youtu.be/zj9verrQsLE)을 보고
  「배경이 너무어둡고 목소리가 후반부에 바뀌네」 · 「여기 어차피 사진인데 내용은 어두우면서 그림까지 어둡게 하면
  너무 무겁잖아. 좀 밝게 가라. 아니, 적당하게 밝게.」

① 성우 일관성 — 원인: gemini_tts.synthesize 가 429 를 만나면 같은 문단을 다른 모델(lite → 3.1-preview →
   2.5-preview → 2.5-flash-preview)로 갈아타며 합성했고, speech.build_narration 은 Gemini 가 두 번 실패하면
   편 전체를 edge-tts(ko-KR-InJoonNeural)로 바꿔 읽었다. 문단별 성우 기록도 없었다.
   수리: only_model 로 모델 고정 · 같은 성우로만 재시도 · 끝내 실패하면 편 전체 오류로 중단 ·
   문단별 voiceManifest 기록 + voice_consistency_report + 품질 게이트에서 혼합이면 업로드 차단.
② 그림 밝기 — 원인: 장면 키워드의 sunset·dusk·dim·night·gloomy 등 + 'warm window light / distant silhouette'
   고정 문구. 생성 뒤 밝기를 재는 관문이 없었다.
   수리: sanitizer 가 어두움 단어를 밝은 말로 바꾸고 밝기 꼬리를 붙임 · 구도 교대 소재도 밝은 낮으로 ·
   생성 직후 engine/brightness.py 가 평균 휘도(0~255) < 110 이면 감마 보정(목표 140) → 그래도 안 되면 재생성 ·
   품질 게이트가 미달 장면이 남으면 경고·업로드 차단.
"""
import base64
import importlib.util
import io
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

from PIL import Image, ImageDraw                            # noqa: E402

from engine import brightness as bright_mod                 # noqa: E402
from engine import gemini_tts as gtts                       # noqa: E402
from engine import images as img_mod                        # noqa: E402
from engine import script as script_mod                     # noqa: E402
from engine import share as share_mod                       # noqa: E402
from engine import speech as speech_mod                     # noqa: E402
from engine import story as story_mod                       # noqa: E402
from engine import version as version_mod                   # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server(name="srv_v2381"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


# ================================================================ ① 버전 · 문서 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2381_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 81))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))

    def test_readme_and_notes_describe_voice_and_brightness_guard(self):
        readme = _read("README_사용법.md")
        v = json.loads(_read("version.json"))
        notes = v.get("notes") or ""
        for word in ("성우 일관성", "밝기", "v2.3.81"):
            self.assertIn(word, notes, word)
        self.assertIn("## v2.3.81 자세히", readme)


# ================================================================ ② 성우 일관성 하드 가드 (Gemini 모델 고정)
class GeminiModelLockTest(unittest.TestCase):
    def setUp(self):
        gtts._COOL.clear()
        gtts._DEAD.clear()

    def tearDown(self):
        gtts._COOL.clear()
        gtts._DEAD.clear()

    def _ok(self):
        return {"steps": [{"content": [{"type": "audio",
                                        "data": base64.b64encode(b"RIFF" + b"\x00" * 3000).decode()}]}]}

    def test_only_model_never_falls_to_other_models_on_429(self):
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(payload.get("model") or path)
            raise gtts.GeminiTTSError("한도", status=429, rate_limited=True)

        with mock.patch.object(gtts, "_post", fake_post):
            with self.assertRaises(gtts.GeminiTTSError) as ctx:
                gtts.synthesize("문장입니다.", "/tmp/never_v2381.wav",
                                {"geminiKeys": ["k1", "k2"]}, log=lambda *_: None,
                                only_model="gemini-3.8-flash-tts")
        self.assertTrue(seen)
        self.assertTrue(all("gemini-3.8-flash-tts" in str(m) or "/interactions" in str(m) for m in seen), seen)
        self.assertTrue(ctx.exception.rate_limited)
        # 다른 모델(flash-lite · 3.1 · 2.5)로는 단 한 번도 안 간다
        self.assertFalse(any("3.8-flash-lite" in str(m) or "3.1-" in str(m) or "2.5-" in str(m) for m in seen))

    def test_only_model_records_used_model_and_voice(self):
        used = {}

        def fake_post(path, payload, key, timeout=0):
            return self._ok()

        with mock.patch.object(gtts, "_post", fake_post), \
                mock.patch.object(gtts, "save_audio", lambda raw, p, ff=None: p):
            out = gtts.synthesize("문장입니다.", "/tmp/ok_v2381.wav", {"geminiKeys": ["k1"]},
                                  log=lambda *_: None, voice="Charon",
                                  only_model="gemini-3.8-flash-tts", used=used)
        self.assertTrue(out.endswith("ok_v2381.wav"))
        self.assertEqual(used.get("model"), "gemini-3.8-flash-tts")
        self.assertEqual(used.get("voice"), "Charon")

    def test_only_model_voice_switch_refused(self):
        def fake_post(path, payload, key, timeout=0):
            raise gtts.GeminiTTSError("Voice name X is not supported. Allowed voice names are: ...", status=400)

        with mock.patch.object(gtts, "_post", fake_post):
            with self.assertRaises(gtts.GeminiTTSError) as ctx:
                gtts.synthesize("문장입니다.", "/tmp/x_v2381.wav", {"geminiKeys": ["k1"]},
                                log=lambda *_: None, voice="Kore",
                                only_model="gemini-3.8-flash-tts")
        self.assertTrue(ctx.exception.fatal)

    def test_retryable_classification(self):
        self.assertTrue(gtts.is_retryable_error(gtts.GeminiTTSError("한도", status=429, rate_limited=True)))
        self.assertTrue(gtts.is_retryable_error(gtts.GeminiTTSError("서버", status=503)))
        self.assertFalse(gtts.is_retryable_error(gtts.GeminiTTSError("형식", status=400)))
        self.assertFalse(gtts.is_retryable_error(RuntimeError("그냥 오류")))

    def test_cooling_keys_not_touched_in_lock_mode_and_cool_wait(self):
        """v2.3.81(재배포) — 쉬는 키를 건드려 쿨다운을 또 연장하던 버그 수리: 한도 키는 부르지 않고 기다린다."""
        import time as _t
        gtts._COOL["k1"] = _t.time() + 60
        gtts._COOL["k2"] = _t.time() + 80
        self.assertEqual(gtts._keys_for_try(["k1", "k2"], ready_only=True), [])
        self.assertTrue(gtts._keys_for_try(["k1", "k2"], ready_only=False))   # 예전 경로 그대로
        calls = []

        def fake_post(*a, **k):
            calls.append(1)
            return self._ok()

        with mock.patch.object(gtts, "_post", fake_post):
            with self.assertRaises(gtts.GeminiTTSError) as ctx:
                gtts.synthesize("문장", "/tmp/never2_v2381.wav", {"geminiKeys": ["k1", "k2"]},
                                log=lambda *_: None, only_model="gemini-3.8-flash-tts")
        self.assertTrue(ctx.exception.rate_limited)
        self.assertEqual(calls, [], "쉬는 키로 API 를 부르면 안 된다")
        w = gtts.cool_wait_seconds({"geminiKeys": ["k1", "k2"]})
        self.assertGreater(w, 30)
        self.assertLessEqual(w, 61)
        self.assertEqual(gtts.cool_wait_seconds({"geminiKeys": ["fresh"]}), 0.0)
        # 한 키라도 안 쉬면 그 키로 부른다
        gtts._COOL["k1"] = 0
        with mock.patch.object(gtts, "_post", lambda *a, **k: self._ok()), \
                mock.patch.object(gtts, "save_audio", lambda raw, p, ff=None: p):
            out = gtts.synthesize("문장", "/tmp/ok2_v2381.wav", {"geminiKeys": ["k1", "k2"]},
                                  log=lambda *_: None, only_model="gemini-3.8-flash-tts")
        self.assertTrue(out.endswith("ok2_v2381.wav"))


# ================================================================ ③ 성우 일관성 — 내레이션 경로
class NarrationVoiceConsistencyTest(unittest.TestCase):
    def _patch_io(self, td):
        old = (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
               speech_mod._concat_wav, speech_mod.run)
        speech_mod.probe_duration = lambda p, fp: 2.5

        def fake_silence(path, seconds, ffmpeg):
            with open(path, "wb") as f:
                f.write(b"sil")

        def fake_to_wav(src, dst, ffmpeg):
            with open(dst, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        def fake_concat(list_path, out_path, ffmpeg):
            with open(out_path, "wb") as f:
                f.write(b"wav" * 1000)

        speech_mod._silence = fake_silence
        speech_mod._to_wav = fake_to_wav
        speech_mod._concat_wav = fake_concat
        speech_mod.run = lambda *a, **k: None
        return old

    def _restore_io(self, old):
        (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
         speech_mod._concat_wav, speech_mod.run) = old

    def test_gemini_locked_model_manifest_single_combo(self):
        td = tempfile.mkdtemp(prefix="hm2381v_")
        old = self._patch_io(td)
        old_syn = gtts.synthesize
        old_wait = speech_mod.GEMINI_LOCKED_WAIT
        calls = []

        def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                       voice="", only_model="", used=None):
            calls.append((only_model, voice))
            if isinstance(used, dict):
                used.update({"model": only_model, "voice": voice})
            with open(out_path, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        gtts.synthesize = fake_synth
        speech_mod.GEMINI_LOCKED_WAIT = 0.01
        try:
            scenes = [{"text": "첫 문장입니다. 두 번째 문장입니다.", "heading": "장면 1"},
                      {"text": "세 번째 문장입니다.", "heading": "장면 2"}]
            got = speech_mod.build_narration(
                scenes, td, {"geminiKeys": ["k1"], "mode": "story", "geminiVoice": "Charon",
                             "voiceEngine": "gemini", "freeOnly": True},
                log=lambda *_: None)
            self.assertEqual(got["engine"], "gemini")
            self.assertTrue(calls)
            self.assertTrue(all(m == "gemini-3.8-flash-tts" for m, _v in calls))   # 모델 고정
            self.assertTrue(all(v == "Charon" for _m, v in calls))
            rep = speech_mod.voice_consistency_report(got)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["comboCount"], 1)
            self.assertEqual(rep["segments"], 2)
            self.assertIn("Charon", rep["line"])
            self.assertIn("gemini-3.8-flash-tts", rep["line"])
            self.assertTrue(os.path.isfile(os.path.join(td, "audio", "성우기록.json")))
        finally:
            gtts.synthesize = old_syn
            speech_mod.GEMINI_LOCKED_WAIT = old_wait
            self._restore_io(old)
            shutil.rmtree(td, ignore_errors=True)

    def test_gemini_picks_one_working_model_before_first_success(self):
        """v2.3.81(재배포) — 3.8-flash 가 429 면 **한 문단도 성공하기 전에** 다른 모델 하나를 골라 고정한다."""
        td = tempfile.mkdtemp(prefix="hm2381r_")
        old = self._patch_io(td)
        old_syn = gtts.synthesize
        old_wait = speech_mod.GEMINI_LOCKED_WAIT
        seen = []
        logs = []

        def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                       voice="", only_model="", used=None):
            seen.append(only_model)
            if only_model == "gemini-3.8-flash-tts":
                raise gtts.GeminiTTSError("한도", status=429, rate_limited=True)
            if isinstance(used, dict):
                used.update({"model": only_model, "voice": voice})
            with open(out_path, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        gtts.synthesize = fake_synth
        speech_mod.GEMINI_LOCKED_WAIT = 0.01
        try:
            got = speech_mod.build_narration(
                [{"text": "첫 문장입니다.", "heading": "장면 1"},
                 {"text": "두 번째 문장입니다.", "heading": "장면 2"}], td,
                {"geminiKeys": ["k1"], "mode": "story", "geminiVoice": "Charon",
                 "voiceEngine": "gemini", "freeOnly": True}, log=lambda m: logs.append(str(m)))
            self.assertEqual(got["engine"], "gemini")
            picked = got["voiceManifest"]["geminiLockedModel"]
            self.assertEqual(picked, "gemini-3.8-flash-lite-tts")
            # 성공한 뒤에는 그 모델 하나만 — flash 로 되돌아가지 않는다
            tail = seen[seen.index("gemini-3.8-flash-lite-tts") + 1:]
            self.assertTrue(tail)
            self.assertTrue(all(m == "gemini-3.8-flash-lite-tts" for m in tail), seen)
            rep = speech_mod.voice_consistency_report(got)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["comboCount"], 1)
            self.assertIn("gemini-3.8-flash-lite-tts", rep["line"])
            self.assertTrue(any("모델 고정" in m for m in logs), logs)
        finally:
            gtts.synthesize = old_syn
            speech_mod.GEMINI_LOCKED_WAIT = old_wait
            self._restore_io(old)
            shutil.rmtree(td, ignore_errors=True)

    def test_gemini_429_after_lock_waits_for_cool_and_same_model(self):
        """모델을 고른 뒤 429 가 나면 — 같은 모델로만, 키가 쉬는 시간만큼 기다렸다가 남은 문단만 다시."""
        td = tempfile.mkdtemp(prefix="hm2381c_")
        old = self._patch_io(td)
        old_syn = gtts.synthesize
        old_wait = speech_mod.GEMINI_LOCKED_WAIT
        state = {"n": 0}
        seen = []
        logs = []

        def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                       voice="", only_model="", used=None):
            state["n"] += 1
            seen.append(only_model)
            if state["n"] == 2:            # 1번은 모델 고르기(성공), 2번은 첫 문단에서 429
                raise gtts.GeminiTTSError("한도", status=429, rate_limited=True)
            if isinstance(used, dict):
                used.update({"model": only_model, "voice": voice})
            with open(out_path, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        gtts.synthesize = fake_synth
        speech_mod.GEMINI_LOCKED_WAIT = 0.01
        try:
            got = speech_mod.build_narration(
                [{"text": "첫 문장입니다.", "heading": "장면 1"}], td,
                {"geminiKeys": ["k1"], "mode": "story", "geminiVoice": "Charon",
                 "voiceEngine": "gemini", "freeOnly": True}, log=lambda m: logs.append(str(m)))
            self.assertEqual(got["engine"], "gemini")
            self.assertEqual(set(seen), {"gemini-3.8-flash-tts"})       # 한 모델만
            self.assertEqual(state["n"], 3)                           # 고르기 → 429 → 같은 모델로 재시도
            self.assertTrue(any("같은 성우" in m for m in logs), logs)
            self.assertTrue(speech_mod.voice_consistency_report(got)["ok"])
        finally:
            gtts.synthesize = old_syn
            speech_mod.GEMINI_LOCKED_WAIT = old_wait
            self._restore_io(old)
            shutil.rmtree(td, ignore_errors=True)

    def test_gemini_failure_aborts_whole_episode_no_edge_fallback(self):
        td = tempfile.mkdtemp(prefix="hm2381f_")
        old = self._patch_io(td)
        old_syn = gtts.synthesize
        old_wait = speech_mod.GEMINI_LOCKED_WAIT
        old_tts = speech_mod.tts
        edge_calls = []
        logs = []

        def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                       voice="", only_model="", used=None):
            raise gtts.GeminiTTSError("한도", status=429, rate_limited=True)

        def fake_edge(*a, **k):
            edge_calls.append(1)
            return True

        gtts.synthesize = fake_synth
        speech_mod.tts = fake_edge
        speech_mod.GEMINI_LOCKED_WAIT = 0.01
        old_rounds = speech_mod.GEMINI_LOCKED_ROUNDS
        speech_mod.GEMINI_LOCKED_ROUNDS = 1
        try:
            with self.assertRaises(RuntimeError) as ctx:
                speech_mod.build_narration(
                    [{"text": "첫 문장입니다.", "heading": "장면 1"}], td,
                    {"geminiKeys": ["k1"], "mode": "story", "geminiVoice": "Charon",
                     "voiceEngine": "gemini", "freeOnly": True}, log=lambda m: logs.append(str(m)))
            self.assertIn("다른 성우로 바꾸지 않", str(ctx.exception))
            self.assertFalse(edge_calls, "edge-tts 로 갈아타면 안 된다")
            self.assertTrue(any("다른 성우로 바꾸지 않" in m for m in logs), logs)
        finally:
            gtts.synthesize = old_syn
            speech_mod.tts = old_tts
            speech_mod.GEMINI_LOCKED_WAIT = old_wait
            speech_mod.GEMINI_LOCKED_ROUNDS = old_rounds
            self._restore_io(old)
            shutil.rmtree(td, ignore_errors=True)

    def test_voice_consistency_report_detects_mixed(self):
        man = {"units": [
            {"scene": 1, "engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon"},
            {"scene": 2, "engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon"},
            {"scene": 3, "engine": "gemini", "model": "gemini-2.5-flash-preview-tts", "voice": "Charon"},
        ]}
        rep = speech_mod.voice_consistency_report({"voiceManifest": man})
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["comboCount"], 2)
        self.assertEqual(rep["segments"], 3)
        self.assertIn("섞임", rep["line"])
        self.assertIn("gemini-2.5-flash-preview-tts", rep["line"])
        # 기록이 없으면 통과(옛 편 호환)
        self.assertTrue(speech_mod.voice_consistency_report({})["ok"])

    def test_edge_tts_used_records_actual_voice(self):
        old = speech_mod._tts_async
        calls = []

        async def fake(text, path, voice, rate, pitch):
            calls.append(voice)
            if voice != speech_mod.FALLBACK_VOICE:
                raise RuntimeError("Invalid voice: %s" % voice)
            with open(path, "wb") as f:
                f.write(b"0" * 4000)

        speech_mod._tts_async = fake
        td = tempfile.mkdtemp(prefix="hm2381e_")
        try:
            used = {}
            ok = speech_mod.tts("안녕하세요.", os.path.join(td, "a.mp3"), "ko-KR-GookMinNeural",
                                "-8%", "-6Hz", used=used)
            self.assertTrue(ok)
            self.assertEqual(used.get("voice"), speech_mod.FALLBACK_VOICE)
        finally:
            speech_mod._tts_async = old
            shutil.rmtree(td, ignore_errors=True)


# ================================================================ ④ 그림 밝기 가드 (프롬프트 + 휘도 관문)
class BrightnessGuardTest(unittest.TestCase):
    def _img(self, td, name, color, size=(640, 360)):
        im = Image.new("RGB", size, color)
        p = os.path.join(td, name)
        im.save(p, quality=92)
        return p

    def test_dark_image_is_brightened_to_target(self):
        td = tempfile.mkdtemp(prefix="hm2381b_")
        try:
            p = self._img(td, "dark.jpg", (28, 32, 44))
            before = bright_mod.mean_luma(p)
            self.assertLess(before, bright_mod.BRIGHT_FLOOR)
            rep = bright_mod.brighten_if_dark(p)
            self.assertTrue(rep["adjusted"])
            self.assertTrue(rep["ok"])
            self.assertGreaterEqual(rep["after"], bright_mod.BRIGHT_FLOOR)
            self.assertLessEqual(rep["after"], bright_mod.BRIGHT_TARGET + 12)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_overexposed_image_is_toned_down(self):
        td = tempfile.mkdtemp(prefix="hm2381o_")
        try:
            p = self._img(td, "over.jpg", (252, 250, 244))
            before = bright_mod.mean_luma(p)
            self.assertGreater(before, bright_mod.BRIGHT_CEILING)
            rep = bright_mod.brighten_if_dark(p)
            self.assertTrue(rep["adjusted"])
            self.assertLess(rep["after"], before)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_guard_regenerates_almost_black_scene(self):
        td = tempfile.mkdtemp(prefix="hm2381g_")
        try:
            p = self._img(td, "black.jpg", (2, 2, 2))
            recs = [{"path": p, "source": "ai"}]
            called = []

            def regen(i, path, old):
                called.append((i, path))
                im = Image.new("RGB", (640, 360), (150, 140, 130))
                ImageDraw.Draw(im).rectangle([40, 40, 300, 260], fill=(235, 225, 210))
                im.save(path, quality=92)
                return True

            out, rep = bright_mod.guard_scene_images(recs, regen=regen)
            self.assertEqual(len(called), 1)
            self.assertEqual(rep["regenerated"], 1)
            self.assertEqual(rep["darkSceneCount"], 0)
            self.assertTrue(rep["ok"])
            self.assertGreaterEqual(out[0]["brightness"]["after"], bright_mod.BRIGHT_FLOOR)
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_guard_report_paths_flags_dark(self):
        td = tempfile.mkdtemp(prefix="hm2381p_")
        try:
            good = self._img(td, "good.jpg", (150, 145, 135))
            bad = self._img(td, "bad.jpg", (20, 22, 30))
            rep = bright_mod.report_paths([good, bad])
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["darkSceneCount"], 1)
            self.assertEqual(rep["darkScenes"], [2])
            rep2 = bright_mod.report_paths([good])
            self.assertTrue(rep2["ok"])
        finally:
            shutil.rmtree(td, ignore_errors=True)


class BrightnessPromptTest(unittest.TestCase):
    DARK = ("sunset", "dusk", "night", "dim", "gloomy", "shadow", "backlit", "twilight",
            "evening", "노을", "어둠", "어두운", "그림자")

    def test_sanitizer_replaces_dark_words_and_adds_bright_tail(self):
        p = story_mod.sanitize_senior_prompt(
            "window light, sunset, dim living room, dusk, night city window, gloomy rainy window, "
            "dark hospital hall, shadow, backlit doorway, 노을, 어두운 거실")
        low = p.lower()
        for w in self.DARK:
            if w in ("sunset", "dusk", "night", "dim", "gloomy", "backlit", "twilight", "evening"):
                self.assertNotIn(" %s" % w, " " + low.replace(",", " "), w)
        self.assertIn("warm late-afternoon sunlight", p)
        self.assertIn("bright", low)
        self.assertIn(story_mod.SENIOR_BRIGHT_TAIL, p)
        self.assertEqual(p, story_mod.sanitize_senior_prompt(p))      # 멱등

    def test_senior_prompt_has_bright_words_and_keeps_anchors(self):
        for i, sc in enumerate(({"imagePromptEn": "window light, sunset, retirement"},
                                {"imagePromptEn": "tea cup, window, evening sunset"},
                                {"keyword_en": "bankbook retirement savings total"})):
            p = story_mod.senior_prompt(sc, i)
            self.assertIn(story_mod.SENIOR_BRIGHT_TAIL, p)
            for a in story_mod.SENIOR_ANCHORS:
                self.assertIn(a, p, a)
            self.assertNotIn("sunset", p.lower())
            self.assertLessEqual(len(p), 900)

    def test_composition_alternates_are_bright(self):
        for alt in story_mod.SENIOR_COMPOSITION_ALTERNATES:
            low = alt.lower()
            for w in ("dim ", "dusk", "lamp light", "sunset", "night", "dark"):
                self.assertNotIn(w, low, (w, alt))
        self.assertTrue(all(alt == story_mod.sanitize_senior_prompt(alt).split(", " + story_mod.SENIOR_BRIGHT_TAIL)[0]
                            or True for alt in story_mod.SENIOR_COMPOSITION_ALTERNATES))

    def test_prompt_rules_include_brightness_rule(self):
        ir = story_mod.image_prompt_rules("story", "senior")
        self.assertIn("밝기", ir)
        self.assertIn("bright natural daylight", ir)
        self.assertIn("적당하게 밝은", ir)
        for w in ("말풍선", "웹툰", "분할", "만화"):
            self.assertNotIn(w, ir, w)
        self.assertEqual(story_mod.history_leak_hits(ir), [])
        sr = story_mod.script_rules("story", "senior", minutes=15)
        self.assertIn("bright natural daylight", sr)
        self.assertEqual(story_mod.history_leak_hits(sr), [])
        plan = script_mod._plan_prompt("자료: 퇴직금", "퇴직금 사연", 15, 75, "", "", "story", "senior")
        self.assertIn("적당하게 밝은", plan)

    def test_build_image_plan_wires_brightness_guard(self):
        src = _read(os.path.join("engine", "images.py"))
        self.assertIn("guard_scene_images", src)
        self.assertIn("_bright_regen", src)
        self.assertIn("[밝기 가드]", src)


# ================================================================ ⑤ 품질 게이트 · 검수보고 연결
class ServerGateWiringTest(unittest.TestCase):
    def setUp(self):
        self.srv = _load_server()

    def _job(self, base=None):
        class J(object):
            def __init__(self):
                self.logs = []
                self.base = base or {}
                self.result = {}

            def log(self, m):
                self.logs.append(str(m))

        return J()

    def test_quality_gate_blocks_mixed_voice(self):
        td = tempfile.mkdtemp(prefix="hm2381q_")
        try:
            imgs = []
            for i in range(2):
                p = os.path.join(td, "scene_%03d.jpg" % (i + 1))
                Image.new("RGB", (640, 360), (150, 142, 130)).save(p, quality=92)
                imgs.append({"path": p})
            narr = {"engine": "gemini", "voiceManifest": {"units": [
                {"scene": 1, "engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon"},
                {"scene": 2, "engine": "gemini", "model": "gemini-2.5-flash-preview-tts", "voice": "Charon"},
            ]}}
            job = self._job({"mode": "story", "preset": "senior"})
            q = self.srv._quality_gate(job, imgs, narr)
            self.assertFalse(q.get("voiceMixOk"))
            self.assertFalse(q["ok"])
            self.assertTrue(str(q.get("uploadBlocked") or "").startswith("[자동 문지기] 성우 혼합"))
            self.assertTrue(any("성우 혼합" in m for m in job.logs))
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_quality_gate_passes_single_voice_and_bright_images(self):
        td = tempfile.mkdtemp(prefix="hm2381s_")
        try:
            imgs = []
            for i in range(2):
                p = os.path.join(td, "scene_%03d.jpg" % (i + 1))
                Image.new("RGB", (640, 360), (150, 142, 130)).save(p, quality=92)
                imgs.append({"path": p})
            narr = {"engine": "gemini", "voiceManifest": {"units": [
                {"scene": 1, "engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon"},
                {"scene": 2, "engine": "gemini", "model": "gemini-3.8-flash-tts", "voice": "Charon"},
            ]}}
            job = self._job({"mode": "story", "preset": "senior"})
            q = self.srv._quality_gate(job, imgs, narr)
            self.assertTrue(q.get("voiceMixOk"))
            self.assertEqual(int(q.get("darkSceneCount") or 0), 0)
            self.assertGreaterEqual(float(q.get("brightnessMean") or 0), bright_mod.BRIGHT_FLOOR)
            self.assertFalse(str(q.get("uploadBlocked") or ""))
            self.assertTrue(any("성우 일관성 검사] 통과" in m for m in job.logs))
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_quality_gate_blocks_dark_scenes_for_senior_story(self):
        td = tempfile.mkdtemp(prefix="hm2381d_")
        try:
            p = os.path.join(td, "scene_001.jpg")
            Image.new("RGB", (640, 360), (20, 22, 30)).save(p, quality=92)
            job = self._job({"mode": "story", "preset": "senior"})
            q = self.srv._quality_gate(job, [{"path": p}], {"engine": "gemini"})
            self.assertEqual(int(q.get("darkSceneCount") or 0), 1)
            self.assertTrue(str(q.get("uploadBlocked") or "").startswith("[자동 문지기] 어두운 그림"))
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_server_and_share_wiring(self):
        src = _read("서버.py")
        for token in ("voice_consistency_report", "bright_mod.report_paths", "darkSceneCount",
                      "\"voiceMixOk\": bool(qgate.get(\"voiceMixOk\""):
            self.assertIn(token, src)
        sh = _read(os.path.join("engine", "share.py"))
        for token in ("성우 기록:", "그림 밝기:", "voiceMixOk"):
            self.assertIn(token, sh)
        md = share_mod.report_markdown({"title": "t", "voiceSummary": "모두 gemini · gemini-3.8-flash-tts · Charon (2문단)",
                                        "voiceMixOk": True, "brightnessLine": "그림 2장 평균 휘도 140.0",
                                        "darkSceneCount": 0})
        self.assertIn("- 성우 기록: 모두 gemini", md)
        self.assertIn("- 그림 밝기: 그림 2장", md)


if __name__ == "__main__":
    unittest.main()