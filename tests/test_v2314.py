# -*- coding: utf-8 -*-
"""v2.3.14 — Gemini 다큐 성우 · 0원 고화질 그림(Z-Image·Qwen) · 원클릭 0원 모드.

성재님 2026-12-16
  "해설톤이 ai야" · "너무어색해"          → Gemini 다큐 성우(gemini-3.8-flash-tts)
  "무료로 그 정도 수준 만드는 방법 찾아"  → 무료 Gemini 키 풀 0원 → 유료 키 → edge-tts
  "전부 히스토리 기능에 장착시켜. 원클릭 제작 가능하게." → 0원 프리셋 + 원격 freeOnly

① gemini_tts — 모델 순서(3.8-flash-tts 1순위 · 2.5-flash-preview-tts 는 종료 예정이라 맨 뒤)
② 키 — 무료 키 먼저 · 유료 키는 마지막, freeOnly 면 유료 키 제외
③ speech.resolve_engine — 설정을 건드리지 않아도 Gemini(0원)가 기본
④ freeimg — Z-Image-Turbo → Qwen-Image → (images) FLUX.1-schnell → Pollinations
⑤ 서버 — 0원 프리셋·성우 미리듣기·상태 payload
⑥ 원격 — voiceEngine·geminiVoice·freeOnly·paidImage
⑦ 대본 — 잘듣세(잘 때 듣는 세계사) 결의 잔잔한 흐름
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import cost as cost_mod        # noqa: E402
from engine import freeimg                 # noqa: E402
from engine import gemini_tts              # noqa: E402
from engine import images as img_mod       # noqa: E402
from engine import remote_cmd as rc        # noqa: E402
from engine import script as script_mod    # noqa: E402
from engine import speech                  # noqa: E402
from engine import util                    # noqa: E402


def _server():
    spec = importlib.util.spec_from_file_location("srv_v2314", os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class ModelOrderTest(unittest.TestCase):
    def test_primary_is_gemini_38_flash_tts(self):
        self.assertEqual(gemini_tts.MODELS[0], "gemini-3.8-flash-tts")
        self.assertEqual(gemini_tts.PRIMARY_MODEL, "gemini-3.8-flash-tts")
        self.assertIn("gemini-3.8-flash-lite-tts", gemini_tts.MODELS)

    def test_dead_25_preview_is_last(self):
        # 2026-11-17 종료 예정 모델은 1순위가 아니라 폴백 맨 뒤
        self.assertEqual(gemini_tts.MODELS[-1], "gemini-2.5-flash-preview-tts")

    def test_chain_can_be_pinned(self):
        chain = gemini_tts.model_chain({"geminiTtsModel": "gemini-3.8-flash-lite-tts"})
        self.assertEqual(chain[0], "gemini-3.8-flash-lite-tts")
        self.assertEqual(len(chain), len(gemini_tts.MODELS))
        self.assertEqual(gemini_tts.model_chain({}), gemini_tts.MODELS)


class BodyTest(unittest.TestCase):
    def test_interaction_body_is_verbatim_plus_style(self):
        body = gemini_tts.interaction_body("475년, 한성이 함락되던 밤입니다.", "Charon",
                                           gemini_tts.STYLE_DOC)
        self.assertEqual(body["model"], "gemini-3.8-flash-tts")
        self.assertEqual(body["response_format"]["type"], "audio")
        part = body["input"][0]["content"][0]
        self.assertEqual(part["text"], "475년, 한성이 함락되던 밤입니다.")
        # 말투 지시는 style 로만 — 대본에 섞이면 그대로 읽힌다
        self.assertEqual(part["annotations"][0]["type"], "speech_metadata")
        self.assertEqual(part["annotations"][0]["style"], gemini_tts.STYLE_DOC)
        self.assertEqual(body["generation_config"]["speech_config"][0]["voice"], "Charon")

    def test_speech_body_uses_response_modalities_audio(self):
        body = gemini_tts.speech_body("안녕하세요", "Orus", "calm")
        gc = body["generationConfig"]
        self.assertEqual(gc["responseModalities"], ["AUDIO"])
        self.assertEqual(gc["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
                         "Orus")

    def test_style_says_quiet_bedtime_narrator(self):
        low = gemini_tts.STYLE_DOC.lower()
        # v2.3.28 — 감속 지시를 빼고 낮고 차분한 정속 낭독톤(deep, calm, low-pitched · steady natural pace)
        self.assertIn("low-pitched", low)
        self.assertIn("calm", low)
        self.assertIn("documentary", low)
        self.assertIn("steady natural pace", low)
        self.assertIn("no excitement", low)
        self.assertNotIn("slow", low)
        self.assertIn("낮고 차분", gemini_tts.STYLE_DOC_KO)
        self.assertIn("정속", gemini_tts.STYLE_DOC_KO)


class AudioExtractTest(unittest.TestCase):
    def test_interactions_steps_audio(self):
        import base64
        wav = b"RIFF" + b"\x00" * 2400
        resp = {"steps": [{"type": "model_output",
                           "content": [{"type": "audio", "data": base64.b64encode(wav).decode()}]}]}
        self.assertEqual(gemini_tts.audio_bytes(resp), wav)

    def test_generate_content_inline_data_pcm(self):
        import base64
        pcm = b"\x01\x02" * 5000
        resp = {"candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "audio/L16;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]}
        self.assertEqual(gemini_tts.audio_bytes(resp), pcm)

    def test_missing_audio_raises(self):
        with self.assertRaises(gemini_tts.GeminiTTSError):
            gemini_tts.audio_bytes({"steps": []})


class KeyOrderTest(unittest.TestCase):
    def test_free_keys_first_paid_last(self):
        s = {"geminiKeys": ["k1", "k2"], "paidGeminiKey": "paid"}
        self.assertEqual(gemini_tts.key_pool(s), ["k1", "k2", "paid"])

    def test_free_only_drops_paid(self):
        s = {"geminiKeys": ["k1"], "paidGeminiKey": "paid"}
        self.assertEqual(gemini_tts.key_pool(s, free_only=True), ["k1"])
        self.assertFalse(gemini_tts.available({"paidGeminiKey": "p"}, free_only=True))
        self.assertTrue(gemini_tts.available({"paidGeminiKey": "p"}))

    def test_no_keys(self):
        self.assertFalse(gemini_tts.available({}))
        self.assertEqual(gemini_tts.key_pool({}), [])

    def test_cooled_key_goes_last(self):
        old = dict(gemini_tts._COOL)
        try:
            gemini_tts._COOL.clear()
            gemini_tts._COOL["k1"] = 9e18
            self.assertEqual(gemini_tts._order_keys(["k1", "k2"])[0], "k2")
        finally:
            gemini_tts._COOL.clear()
            gemini_tts._COOL.update(old)


class ResolveEngineTest(unittest.TestCase):
    def test_free_with_keys_is_gemini(self):
        self.assertEqual(speech.resolve_engine({"geminiKeys": ["k"]}), "gemini")

    def test_no_keys_is_free(self):
        self.assertEqual(speech.resolve_engine({}), "free")
        self.assertEqual(speech.resolve_engine({"voiceEngine": "gemini"}), "free")

    def test_forced_gemini(self):
        self.assertEqual(speech.resolve_engine({"voiceEngine": "gemini", "geminiKeys": ["k"]}),
                         "gemini")

    def test_auto_off_keeps_edge_tts(self):
        s = {"geminiKeys": ["k"], "voiceAuto": False}
        self.assertEqual(speech.resolve_engine(s), "free")

    def test_free_only_ignores_paid_key(self):
        s = {"paidGeminiKey": "p", "freeOnly": True}
        self.assertEqual(speech.resolve_engine(s), "free")
        s2 = {"geminiKeys": ["k"], "paidGeminiKey": "p", "freeOnly": True}
        self.assertEqual(speech.resolve_engine(s2), "gemini")

    def test_elevenlabs_needs_key_and_voice(self):
        s = {"voiceEngine": "elevenlabs", "elevenKey": "x", "elevenVoiceId": "v"}
        self.assertEqual(speech.resolve_engine(s), "elevenlabs")
        self.assertEqual(speech.resolve_engine({"voiceEngine": "elevenlabs"}), "free")

    def test_gemini_pause_is_longer(self):
        self.assertEqual(speech.narration_pause(0.34, "free"), 0.34)
        self.assertAlmostEqual(speech.narration_pause(0.34, "gemini"), 0.44, places=3)
        self.assertLessEqual(speech.narration_pause(0.78, "gemini"), 0.8)


class VoicePickTest(unittest.TestCase):
    def test_profile_defaults(self):
        self.assertEqual(gemini_tts.voice_for_profile("doc_male_calm"), "Charon")
        self.assertEqual(gemini_tts.voice_for_profile("doc_male_deep"), "Alnilam")
        self.assertEqual(gemini_tts.voice_for_profile("doc_female_calm"), "Kore")

    def test_setting_wins(self):
        self.assertEqual(gemini_tts.voice_for_profile("doc_male_calm", {"geminiVoice": "Orus"}),
                         "Orus")

    def test_unknown_setting_falls_back(self):
        self.assertEqual(gemini_tts.voice_for_profile("doc_male_calm", {"geminiVoice": "Nobody"}),
                         "Charon")

    def test_every_voice_is_prebuilt_family(self):
        self.assertGreaterEqual(len(gemini_tts.VOICES), 6)
        self.assertIn("Charon", gemini_tts.VOICE_NAMES)


class SettingsTest(unittest.TestCase):
    def test_defaults_keep_zero_cost(self):
        s = util.DEFAULT_SETTINGS
        self.assertEqual(s["voiceEngine"], "free")
        self.assertTrue(s["voiceAuto"])
        self.assertFalse(s["freeOnly"])
        self.assertEqual(s["geminiVoice"], "")

    def test_voice_engine_accepts_gemini(self):
        self.assertIn("gemini", util.VOICES)
        self.assertIn("gemini", cost_mod.VOICE_MODELS)

    def test_normalize_drops_unknown_voice(self):
        old = util.SETTINGS_PATH
        td = tempfile.mkdtemp()
        try:
            util.SETTINGS_PATH = os.path.join(td, "설정.json")
            util.write_json(util.SETTINGS_PATH, {"geminiVoice": "Nobody", "voiceEngine": "gemini"})
            s = util.load_settings()
            self.assertEqual(s["geminiVoice"], "")
            self.assertEqual(s["voiceEngine"], "gemini")
        finally:
            util.SETTINGS_PATH = old
            import shutil
            shutil.rmtree(td, ignore_errors=True)

    def test_estimate_free_keys_is_zero(self):
        est = cost_mod.estimate(5, "free", False, "gemini")
        voice = [p for p in est["parts"] if p["key"] == "voice"][0]
        self.assertEqual(voice["won"], 0)
        self.assertIn("무료 키 0원", voice["label"])
        self.assertEqual(est["total"], 0)

    def test_estimate_paid_key_is_under_120_won(self):
        est = cost_mod.estimate(5, "free", False, "gemini", free_keys=True, paid_key=True)
        voice = [p for p in est["parts"] if p["key"] == "voice"][0]
        self.assertGreater(voice["won"], 40)
        self.assertLess(voice["won"], 120)


class FreeHDTest(unittest.TestCase):
    def test_chain_order(self):
        kinds = [s["kind"] for s in freeimg.SPACES]
        self.assertEqual(kinds[0], "zimage")
        self.assertIn("qwen", kinds)
        self.assertEqual(freeimg.SPACES[0]["id"], "mrfakename/Z-Image-Turbo")

    def test_base_url(self):
        self.assertEqual(freeimg.base_url("Qwen/Qwen-Image"), "https://qwen-qwen-image.hf.space")
        self.assertEqual(freeimg.base_url("mrfakename/Z-Image-Turbo"),
                         "https://mrfakename-z-image-turbo.hf.space")

    def test_build_data_zimage_named_params(self):
        params = [{"parameter_name": "prompt"}, {"parameter_name": "height"},
                  {"parameter_name": "width"}, {"parameter_name": "num_inference_steps"},
                  {"parameter_name": "seed"}, {"parameter_name": "randomize_seed"}]
        d = freeimg.build_data(params, "백제 성벽", seed=7, steps=8)
        self.assertEqual(d[0], "백제 성벽")
        self.assertEqual(d[1], 720)
        self.assertEqual(d[2], 1280)
        self.assertEqual(d[3], 8)
        self.assertEqual(d[4], 7)
        self.assertFalse(d[5])

    def test_build_data_picks_16x9_enum(self):
        params = [{"parameter_name": "prompt"},
                  {"parameter_name": "resolution",
                   "type": {"enum": ["1024x1024 ( 1:1 )", "1280x720 ( 16:9 )"]}},
                  {"parameter_name": "aspect_ratio", "type": {"enum": ["1:1", "9:16", "16:9"]}}]
        d = freeimg.build_data(params, "p")
        self.assertEqual(d[1], "1280x720 ( 16:9 )")
        self.assertEqual(d[2], "16:9")

    def test_build_data_keeps_unknown_default(self):
        params = [{"parameter_name": "prompt"}, {"parameter_name": "shift",
                                                 "parameter_default": 3.0},
                  {"parameter_name": "prompt_enhance", "parameter_default": True}]
        d = freeimg.build_data(params, "p")
        self.assertEqual(d[1], 3.0)
        self.assertFalse(d[2])

    def test_generate_raw_falls_to_next_space(self):
        calls = []
        old = (freeimg.endpoint, freeimg.submit, freeimg.poll, freeimg.download)
        png = b"\x89PNG" + b"\x00" * 5000
        try:
            def ep(space, token):
                calls.append(space["id"])
                if space["kind"] == "zimage" and len([c for c in calls if "Z-Image" in c]) == 1:
                    raise freeimg.FreeHDError("boom", fatal=True)
                return "/infer", [{"parameter_name": "prompt"}]
            freeimg.endpoint = ep
            freeimg.submit = lambda *a, **k: "eid"
            freeimg.poll = lambda *a, **k: "http://x/y.png"
            freeimg.download = lambda *a, **k: png
            with tempfile.TemporaryDirectory() as td:
                raw = freeimg.generate_raw("p", "hf_x", log=lambda *_: None)
                self.assertEqual(raw, png)
            self.assertTrue(any("Qwen" in c for c in calls) or len(calls) > 1)
        finally:
            freeimg.endpoint, freeimg.submit, freeimg.poll, freeimg.download = old
            freeimg._DEAD.clear()

    def test_dead_space_is_skipped(self):
        old = dict(freeimg._DEAD)
        try:
            freeimg._DEAD.clear()
            freeimg._DEAD[freeimg.SPACES[0]["id"]] = 9e18
            alive = [s["id"] for s in freeimg.alive_spaces()]
            self.assertNotIn(freeimg.SPACES[0]["id"], alive)
        finally:
            freeimg._DEAD.clear()
            freeimg._DEAD.update(old)

    def test_status_lists_fallback(self):
        st = freeimg.status("hf_x")
        self.assertTrue(st["token"])
        self.assertEqual(st["fallback"], ["FLUX.1-schnell", "Pollinations"])


class ImagePlanTest(unittest.TestCase):
    def setUp(self):
        # v2.3.15 — 빈 칸은 '다른 그림 재시도(_unique_fill_one)'를 거친다. 시험은 네트워크 없이 확인.
        self._old_fill = img_mod._unique_fill_one
        img_mod._unique_fill_one = lambda *a, **k: None

    def tearDown(self):
        img_mod._unique_fill_one = self._old_fill

    def _scenes(self, n=2):
        return [{"heading": "장면 %d" % i, "keyword_ko": "백제", "keyword_en": "baekje",
                 "imagePromptEn": "Baekje fortress %d" % i} for i in range(n)]

    def _fake(self, tag, calls, out=None):
        def fn(scenes, *a, **k):
            calls.append(tag)
            idx = k.get("indices") or list(range(len(scenes)))
            res = out if out is not None else {}
            return res
        return fn

    def test_hd_first_for_history_with_token(self):
        calls = []
        old = (img_mod._hd_images, img_mod._hf_images, img_mod._free_ai_images)
        td = tempfile.mkdtemp()
        try:
            img_mod._hd_images = self._fake("hd", calls)
            img_mod._hf_images = self._fake("flux", calls)
            img_mod._free_ai_images = self._fake("poll", calls)
            out = img_mod.build_image_plan(self._scenes(), {"title": "t"}, td, log=lambda *_: None,
                                           settings={"imageEngine": "free", "hfToken": "hf_x",
                                                     "mode": "history"})
            self.assertEqual(calls, ["hd", "flux", "poll"])
            self.assertEqual(len(out), 2)
        finally:
            img_mod._hd_images, img_mod._hf_images, img_mod._free_ai_images = old

    def test_hd_failure_goes_flux_then_pollinations(self):
        calls = []
        old = (img_mod._hd_images, img_mod._hf_images, img_mod._free_ai_images)
        td = tempfile.mkdtemp()
        try:
            def hd(*a, **k):
                calls.append("hd")
                raise freeimg.FreeHDError("quota", fatal=True, status=503)
            img_mod._hd_images = hd
            img_mod._hf_images = self._fake("flux", calls)
            img_mod._free_ai_images = self._fake("poll", calls)
            img_mod.build_image_plan(self._scenes(), {"title": "t"}, td, log=lambda *_: None,
                                     settings={"imageEngine": "free", "hfToken": "hf_x",
                                               "mode": "history"})
            self.assertEqual(calls, ["hd", "flux", "poll"])
        finally:
            img_mod._hd_images, img_mod._hf_images, img_mod._free_ai_images = old

    def test_no_token_keeps_pollinations(self):
        calls = []
        old = (img_mod._hd_images, img_mod._free_ai_images)
        td = tempfile.mkdtemp()
        try:
            img_mod._hd_images = self._fake("hd", calls)
            img_mod._free_ai_images = self._fake("poll", calls)
            img_mod.build_image_plan(self._scenes(), {"title": "t"}, td, log=lambda *_: None,
                                     settings={"imageEngine": "free", "mode": "history"})
            self.assertEqual(calls, ["poll"])
        finally:
            img_mod._hd_images, img_mod._free_ai_images = old

    def test_prompt_has_period_positive_guard(self):
        suffix = img_mod.hd_prompt_suffix()
        self.assertIn("ancient period setting only", suffix)
        self.assertIn("no modern city", suffix)


class RemoteCmdTest(unittest.TestCase):
    BASE = {"id": "2026-12-16-hm-20", "approved": True, "topic": "백제 한성 함락"}

    def test_voice_fields_carried(self):
        c = rc.normalize(dict(self.BASE, voiceEngine="gemini", voiceName="Orus",
                              freeOnly=True, paidImage=False))
        self.assertEqual(c["voiceEngine"], "gemini")
        self.assertEqual(c["geminiVoice"], "Orus")
        self.assertTrue(c["freeOnly"])
        self.assertFalse(c["paidImage"])
        req = rc.build_request(c)
        self.assertEqual(req["voiceEngine"], "gemini")
        self.assertEqual(req["geminiVoice"], "Orus")
        self.assertTrue(req["freeOnly"])
        self.assertFalse(req["paidImage"])

    def test_absent_means_none(self):
        c = rc.normalize(self.BASE)
        self.assertIsNone(c["voiceEngine"])
        self.assertIsNone(c["freeOnly"])
        req = rc.build_request(c)
        self.assertNotIn("voiceEngine", req)
        self.assertNotIn("freeOnly", req)

    def test_edge_engine_kept(self):
        self.assertEqual(rc.normalize(dict(self.BASE, voiceEngine="edge"))["voiceEngine"], "edge")

    def test_unknown_engine_becomes_auto(self):
        self.assertEqual(rc.normalize(dict(self.BASE, voiceEngine="siri"))["voiceEngine"], "auto")


class ServerHelperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _server()

    def test_voice_override_respects_request(self):
        self.assertEqual(self.srv._voice_override({"voiceEngine": "free"}, {"voiceEngine": "gemini"}),
                         "gemini")
        self.assertEqual(self.srv._voice_override({"voiceEngine": "gemini"}, {}), "gemini")

    def test_apply_voice_choice_free_is_auto(self):
        s = {}
        self.srv._apply_voice_choice(s, "free")
        self.assertEqual(s["voiceEngine"], "free")
        self.assertTrue(s["voiceAuto"])
        self.srv._apply_voice_choice(s, "edge")
        self.assertFalse(s["voiceAuto"])
        self.srv._apply_voice_choice(s, "gemini", "Orus")
        self.assertEqual(s["voiceEngine"], "gemini")
        self.assertEqual(s["geminiVoice"], "Orus")

    def test_free_override_turns_off_paid(self):
        s = {"imageEngine": "nano3", "veoOpening": True}
        free_only, paid_ok = self.srv._free_override(s, {"freeOnly": True})
        self.assertTrue(free_only)
        self.assertFalse(paid_ok)
        self.assertEqual(s["imageEngine"], "free")
        self.assertFalse(s["veoOpening"])

    def test_paid_image_false_is_free(self):
        s = {"imageEngine": "flash", "veoOpening": True}
        free_only, paid_ok = self.srv._free_override(s, {"paidImage": False})
        self.assertFalse(paid_ok)
        self.assertEqual(s["imageEngine"], "free")
        self.assertFalse(s["veoOpening"])
        self.assertFalse(free_only)

    def test_keeps_paid_when_no_flag(self):
        s = {"imageEngine": "nano3", "veoOpening": True}
        free_only, paid_ok = self.srv._free_override(s, {})
        self.assertFalse(free_only)
        self.assertTrue(paid_ok)
        self.assertEqual(s["imageEngine"], "nano3")
        self.assertTrue(s["veoOpening"])

    def test_paid_choice_clears_free_only(self):
        s = {"freeOnly": True}
        self.srv._clear_free_if_paid(s, {"imageEngine": "nano3"})
        self.assertFalse(s["freeOnly"])
        s2 = {"freeOnly": True}
        self.srv._clear_free_if_paid(s2, {"veoOpening": True})
        self.assertFalse(s2["freeOnly"])

    def test_free_choice_keeps_free_only(self):
        s = {"freeOnly": True}
        self.srv._clear_free_if_paid(s, {"imageEngine": "free", "imageFallback": True})
        self.assertTrue(s["freeOnly"])

    def test_state_payload_has_voice_and_hd(self):
        st = self.srv.state_payload()
        for key in ("voiceEngine", "voiceAuto", "freeOnly", "voiceResolved",
                    "geminiTts", "freeHd"):
            self.assertIn(key, st)
        self.assertEqual(st["geminiTts"]["model"], "gemini-3.8-flash-tts")
        self.assertIn("Z-Image", " ".join(st["freeHd"]["chain"]))


class ScriptToneTest(unittest.TestCase):
    def test_jaldeutse_block_present(self):
        s = script_mod.STYLE
        self.assertIn("잘듣세", s)
        self.assertIn("잔잔", s)
        self.assertIn("물 흐르듯", s)
        self.assertIn("다다다", s)          # 몰아치는 리듬 금지 문구
        self.assertIn("~했습니다", s)        # 기존 담담한 톤 유지

    def test_doc_rules_keep_flow(self):
        d = script_mod.DOC_RULES
        self.assertIn("흐름(잘듣세 결)", d)
        self.assertIn("장면당 글자수", d)


class UiTest(unittest.TestCase):
    def test_voice_engine_and_preset_in_html(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('value="gemini"', html)
        self.assertIn("0원 최고품질로 맞추기", html)
        self.assertIn("/api/preset/free", html)
        self.assertIn("/api/voice-preview", html)
        self.assertIn("geminiVoice", html)


class SynthesizeTest(unittest.TestCase):
    """키가 없어도 호출 흐름을 검증한다 — _post 를 가짜로 바꾸고 429·400·성공을 섞는다."""

    def setUp(self):
        gemini_tts._COOL.clear()
        gemini_tts._DEAD.clear()

    def tearDown(self):
        gemini_tts._COOL.clear()
        gemini_tts._DEAD.clear()

    def _ok_resp(self):
        import base64
        return {"steps": [{"content": [{"type": "audio",
                                        "data": base64.b64encode(b"RIFF" + b"\x00" * 3000).decode()}]}]}

    def test_rotates_key_on_429(self):
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(key)
            if key == "k1":
                raise gemini_tts.GeminiTTSError("한도", status=429, rate_limited=True)
            return self._ok_resp()

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                out = gemini_tts.synthesize("문장입니다.", os.path.join(td, "a.wav"),
                                            {"geminiKeys": ["k1", "k2"]}, log=lambda *_: None)
                self.assertTrue(out.endswith("a.wav"))
        self.assertIn("k1", seen)
        self.assertIn("k2", seen)

    def test_400_moves_to_next_model(self):
        models = []
        payloads = []

        def fake_post(path, payload, key, timeout=0):
            models.append(payload.get("model") or path)
            payloads.append(json.dumps(payload, sort_keys=True))
            if len(models) <= 2:      # 3.8 두 형식 모두 400
                raise gemini_tts.GeminiTTSError("형식", status=400)
            return self._ok_resp()

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                out = gemini_tts.synthesize("문장입니다.", os.path.join(td, "b.wav"),
                                            {"geminiKeys": ["k1"]}, log=lambda *_: None)
                self.assertTrue(out.endswith("b.wav"))
        self.assertEqual(models[0], "gemini-3.8-flash-tts")
        self.assertNotEqual(payloads[1], payloads[0])      # 같은 모델·대안 형식
        self.assertNotIn("gemini-3.8-flash-tts", str(models[2]))   # 다음 모델

    def test_nothing_works_raises(self):
        def fake_post(path, payload, key, timeout=0):
            raise gemini_tts.GeminiTTSError("서버", status=503)

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts.time, "sleep", lambda *_: None):
            with self.assertRaises(gemini_tts.GeminiTTSError):
                gemini_tts.synthesize("문장입니다.", "/tmp/x.wav", {"geminiKeys": ["k1"]},
                                      log=lambda *_: None)

    def test_no_keys_is_fatal(self):
        with self.assertRaises(gemini_tts.GeminiTTSError) as ctx:
            gemini_tts.synthesize("문장", "/tmp/x.wav", {}, log=lambda *_: None)
        self.assertTrue(ctx.exception.fatal)

    def test_free_only_never_calls_paid_key(self):
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(key)
            return self._ok_resp()

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                gemini_tts.synthesize("문장", os.path.join(td, "c.wav"),
                                      {"geminiKeys": ["free1"], "paidGeminiKey": "paid"},
                                      free_only=True, log=lambda *_: None)
        self.assertEqual(seen, ["free1"])


class FfmpegAudioTest(unittest.TestCase):
    """PCM 24kHz 바이트를 실제로 WAV 로 바꾸는지 (ffmpeg 이 있을 때만)."""

    def test_pcm_saved_as_wav(self):
        ffmpeg, ffprobe = util.find_ffmpeg(lambda *_: None)
        if not ffmpeg:
            self.skipTest("ffmpeg 없음")
        pcm = b"\x00\x01" * 24000          # 1초 24kHz 모노 16bit
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "a.wav")
            gemini_tts.save_audio(pcm, out, ffmpeg)
            dur = util.probe_duration(out, ffprobe)
            self.assertAlmostEqual(dur, 1.0, delta=0.15)


if __name__ == "__main__":
    unittest.main()
