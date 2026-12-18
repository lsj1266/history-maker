# -*- coding: utf-8 -*-
"""v2.3.20 — Gemini 성우 400 수리 · 주제 지정(인경궁) 지키기 · 잘듣세 세계사 필터 · 한국사 복식 고증.

성재님 2026-12-18
  "영화 듄 제작 중지 + Gemini 성우 400 오류 수리 후 인경궁 다시 돌리기"
  "쌍성총관부 영상 이상해" (현대풍·일본풍·애니풍 소녀 얼굴)

① gemini_tts — speech_metadata 는 3.8 전용(3.1/2.5 에 넣으면 400) · 유료 키가 차례를 못 받던 것
② 원격 명령 — 0원 고정(freeOnly)이 설정에 남아 유료 키를 막던 것 · imageEngine 선택 · stop 명령
③ 주제 — '인경궁 — 부제' 꼴을 통째로 검색해 1순위 사료(쌍성총관부)가 주제를 덮던 것
④ 잘듣세 — category:'세계사' 인데 《영화 듄》 이 골라진 것 (분야 한글 이름도 못 알아듣던 것)
⑤ 한국사 그림 — 한복·전통 복식·한옥 고증 + 애니풍 소녀·현대 옷·기모노·한푸 금지
"""
import base64
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import gemini_tts                    # noqa: E402
from engine import images as img_mod             # noqa: E402
from engine import remote_cmd as rc              # noqa: E402
from engine import script as script_mod          # noqa: E402
from engine import sources as src_mod            # noqa: E402
from engine import topics as topics_mod          # noqa: E402
from engine import ytstory as yt_mod             # noqa: E402
from tests.test_remote_cmd import JsonServer     # noqa: E402


def _server():
    spec = importlib.util.spec_from_file_location("srv_v2320", os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ================================================================== 1. Gemini TTS 400
class GeminiTtsBodyTest(unittest.TestCase):
    def test_generate_content_body_has_no_speech_metadata(self):
        # 3.1/2.5 preview 는 speech_metadata 를 받으면 400 "Speech metadata is not supported for this model"
        body = gemini_tts.speech_body("475년, 한성이 함락되던 밤입니다.", "Charon", gemini_tts.STYLE_DOC)
        raw = json.dumps(body, ensure_ascii=False)
        self.assertNotIn("speech_metadata", raw)
        self.assertNotIn("speechMetadata", raw)
        part = body["contents"][0]["parts"][0]
        self.assertEqual(part["text"], "475년, 한성이 함락되던 밤입니다.")
        gc = body["generationConfig"]
        self.assertEqual(gc["responseModalities"], ["AUDIO"])
        self.assertEqual(gc["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"], "Charon")

    def test_interaction_body_keeps_style_annotation_for_38(self):
        body = gemini_tts.interaction_body("문장입니다.", "Charon", gemini_tts.STYLE_DOC)
        part = body["input"][0]["content"][0]
        self.assertEqual(part["annotations"][0]["type"], "speech_metadata")
        self.assertEqual(part["annotations"][0]["style"], gemini_tts.STYLE_DOC)

    def test_interaction_minimal_drops_annotations(self):
        body = gemini_tts.interaction_body_minimal("문장입니다.", "Charon", gemini_tts.STYLE_DOC)
        raw = json.dumps(body, ensure_ascii=False)
        self.assertNotIn("speech_metadata", raw)
        self.assertNotIn("annotations", raw)

    def test_legacy_model_payload_never_contains_speech_metadata(self):
        """3.8 이 모두 실패하면 generateContent(3.1 preview)로 넘어가는데, 그 본문에 speech_metadata 가 없어야 한다."""
        calls = []

        def fake_post(path, payload, key, timeout=0):
            calls.append((path, json.dumps(payload, ensure_ascii=False)))
            if "/interactions" in path:
                raise gemini_tts.GeminiTTSError("한도", status=429, rate_limited=True)
            return {"candidates": [{"content": {"parts": [
                {"inlineData": {"mimeType": "audio/L16;rate=24000",
                                "data": base64.b64encode(b"\x01\x02" * 3000).decode()}}]}}]}

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                out = gemini_tts.synthesize("문장입니다.", os.path.join(td, "a.wav"),
                                            {"geminiKeys": ["k1"]}, log=lambda *_: None)
                self.assertTrue(out.endswith("a.wav"))
        gen = [p for p in calls if "generateContent" in p[0]]
        self.assertTrue(gen, "3.1 preview generateContent 로 넘어갔어야 한다")
        self.assertNotIn("speech_metadata", gen[0][1])


class GeminiTtsKeyTest(unittest.TestCase):
    def setUp(self):
        gemini_tts._COOL.clear()
        gemini_tts._DEAD.clear()

    def tearDown(self):
        gemini_tts._COOL.clear()
        gemini_tts._DEAD.clear()

    def _ok(self):
        return {"steps": [{"content": [{"type": "audio",
                                        "data": base64.b64encode(b"RIFF" + b"\x00" * 3000).decode()}]}]}

    def test_free_keys_429_falls_to_paid_key(self):
        """무료 키가 전부 429 면 유료 키로 넘어가 성공한다 (전에는 유료 키가 묻혀 차례가 없었다)."""
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(key)
            if key in ("f1", "f2"):
                raise gemini_tts.GeminiTTSError("한도", status=429, rate_limited=True)
            return self._ok()

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                out = gemini_tts.synthesize("문장입니다.", os.path.join(td, "a.wav"),
                                            {"geminiKeys": ["f1", "f2"], "paidGeminiKey": "paid"},
                                            log=lambda *_: None)
                self.assertTrue(out.endswith("a.wav"))
        self.assertIn("paid", seen)
        self.assertEqual(seen[0], "f1")        # 무료 키를 먼저 본다

    def test_free_key_ok_never_uses_paid(self):
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(key)
            return self._ok()

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post), \
                unittest.mock.patch.object(gemini_tts, "save_audio", lambda raw, p, ff=None: p):
            with tempfile.TemporaryDirectory() as td:
                gemini_tts.synthesize("문장입니다.", os.path.join(td, "a.wav"),
                                      {"geminiKeys": ["f1"], "paidGeminiKey": "paid"},
                                      log=lambda *_: None)
        self.assertEqual(seen, ["f1"])

    def test_free_only_never_touches_paid_even_if_all_429(self):
        seen = []

        def fake_post(path, payload, key, timeout=0):
            seen.append(key)
            raise gemini_tts.GeminiTTSError("한도", status=429, rate_limited=True)

        with unittest.mock.patch.object(gemini_tts, "_post", fake_post):
            with self.assertRaises(gemini_tts.GeminiTTSError):
                with tempfile.TemporaryDirectory() as td:
                    gemini_tts.synthesize("문장입니다.", os.path.join(td, "a.wav"),
                                          {"geminiKeys": ["f1"], "paidGeminiKey": "paid"},
                                          free_only=True, log=lambda *_: None)
        self.assertNotIn("paid", seen)

    def test_all_free_cooled_puts_paid_first(self):
        gemini_tts._COOL["f1"] = 9e18
        gemini_tts._COOL["f2"] = 9e18
        order = gemini_tts._keys_for_try(["f1", "f2", "paid"], paid_key="paid")
        self.assertEqual(order[0], "paid")
        full = gemini_tts._order_keys(["f1", "f2", "paid"], paid_key="paid")
        self.assertEqual(full[0], "paid")

    def test_paid_key_is_after_ready_free_keys(self):
        order = gemini_tts._keys_for_try(["f1", "f2", "paid"], paid_key="paid")
        self.assertEqual(order[:3], ["f1", "f2", "paid"])


# ================================================================== 2. 0원 고정 · 그림 엔진 · stop
class ServerOverrideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _server()

    def test_explicit_free_only_false_clears_stale_setting(self):
        # 12-17 0원 명령이 남긴 freeOnly:true 때문에 12-18 유료 명령에서 유료 키가 막혔다
        s = {"freeOnly": True, "imageEngine": "free"}
        free_only, paid_ok = self.srv._free_override(s, {"freeOnly": False, "paidImage": True})
        self.assertFalse(free_only)
        self.assertTrue(paid_ok)
        self.assertFalse(s["freeOnly"])

    def test_free_only_true_still_locks_paid(self):
        s = {"freeOnly": False, "imageEngine": "nano3", "veoOpening": True}
        free_only, paid_ok = self.srv._free_override(s, {"freeOnly": True})
        self.assertTrue(free_only)
        self.assertFalse(paid_ok)
        self.assertTrue(s["freeOnly"])
        self.assertEqual(s["imageEngine"], "free")
        self.assertFalse(s["veoOpening"])

    def test_image_engine_override_paid_clears_free_only(self):
        s = {"freeOnly": True, "imageEngine": "free"}
        eng = self.srv._image_engine_override(s, {"imageEngine": "nano3"})
        self.assertEqual(eng, "nano3")
        self.assertEqual(s["imageEngine"], "nano3")
        self.assertFalse(s["freeOnly"])

    def test_image_engine_override_ignores_unknown(self):
        s = {"imageEngine": "free"}
        self.assertEqual(self.srv._image_engine_override(s, {"imageEngine": "hacker"}), "")
        self.assertEqual(s["imageEngine"], "free")

    def test_remote_normalize_reads_image_engine(self):
        c = rc.normalize({"id": "x1", "kind": "auto_batch", "imageEngine": "Nano3", "approved": True})
        self.assertEqual(c["imageEngine"], "nano3")
        req = rc.build_request(c)
        self.assertEqual(req["imageEngine"], "nano3")
        c2 = rc.normalize({"id": "x2", "approved": True})
        self.assertEqual(c2["imageEngine"], "")
        self.assertNotIn("imageEngine", rc.build_request(c2))


class StopCommandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _server()

    def test_stop_kind_is_supported(self):
        c = rc.normalize({"id": "stop-1", "kind": "stop", "approved": True})
        self.assertTrue(c["supported"])
        self.assertEqual(c["kind"], "stop")
        self.assertEqual(rc.command_label(c), "제작 중지")
        c2 = rc.normalize({"id": "stop-2", "kind": "cancel", "approved": True})
        self.assertTrue(c2["supported"])

    def test_remote_execute_stop_stops_running_batch_and_job(self):
        class B:
            def __init__(self):
                self.status = "running"
                self.id = "auto-test"
                self.stopped = False

            def stop(self):
                self.stopped = True

        class J:
            def __init__(self):
                self.status = "running"
                self.stop = threading.Event()
                self.input = "인경궁"

        b, j = B(), J()
        self.srv.BATCHES["auto-test"] = b
        self.srv.JOBS["job-test"] = j
        try:
            res = self.srv._remote_execute({"kind": "stop"})
        finally:
            self.srv.BATCHES.pop("auto-test", None)
            self.srv.JOBS.pop("job-test", None)
        self.assertTrue(res.get("ok"))
        self.assertTrue(b.stopped)
        self.assertTrue(j.stop.is_set())
        self.assertIn("중지", res.get("topics", [""])[0])

    def test_remote_execute_stop_with_nothing_running(self):
        res = self.srv._remote_execute({"kind": "stop"})
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("batchId"), "stop")

    def test_poll_once_runs_stop_before_waiting_command(self):
        with tempfile.TemporaryDirectory() as td:
            srv = JsonServer(td)
            try:
                srv.put("remote_cmd.json", {"commands": [
                    {"id": "batch-1", "kind": "auto_batch", "topic": "인경궁", "approved": True},
                    {"id": "stop-1", "kind": "stop", "approved": True}]})
                seen = []

                def execute(cmd):
                    seen.append(cmd["kind"])
                    return {"ok": True, "batchId": "x", "topics": []}

                out = rc.poll_once(url=srv.base + "/remote_cmd.json",
                                   seen_path_=os.path.join(td, ".remote_seen.json"),
                                   execute=execute, log=lambda *_: None)
                self.assertTrue(out.get("ok"))
                self.assertEqual(seen[0], "stop")
            finally:
                srv.close()


# ================================================================== 3. 주제 지정 지키기
class TopicPreserveTest(unittest.TestCase):
    TOPIC = "인경궁 — 광해군이 세우고 인조가 헐어버린 비운의 궁궐"

    def test_primary_subject_strips_subtitle(self):
        self.assertEqual(src_mod.primary_subject(self.TOPIC), "인경궁")
        self.assertEqual(src_mod.primary_subject("1453 콘스탄티노플 함락"), "1453 콘스탄티노플 함락")
        self.assertEqual(src_mod.primary_subject("평양 천도와 남진 (475년 백제 한성 함락)"),
                         "평양 천도와 남진 (475년 백제 한성 함락)")

    def test_relevance_keeps_unrelated_historynet_doc_out(self):
        terms = src_mod.relevance_terms(self.TOPIC)
        self.assertIn("인경궁", terms)
        self.assertFalse(src_mod.is_relevant_hit(
            {"title": "쌍성총관부의 설치와 수복", "snippet": "아들 조인벽·조인경을 데리고…"}, terms))
        self.assertTrue(src_mod.is_relevant_hit(
            {"title": "04. 조선 왕조의 궁 궐", "snippet": "광해군은 인경궁(仁慶宮)을 지었다"}, terms))

    def test_historynet_filters_by_relevance(self):
        page = ('<section class="searchWrap"><div class="ptit2">사료로 본 한국사</div>'
                '<a href="/id/1"><dl><dt>쌍성총관부의 설치와 수복</dt>'
                '<dd>' + "쌍성총관부 이야기를 길게 적은 발췌 " * 6 + '</dd></dl></a></section>'
                '<section class="searchWrap"><div class="ptit2">한국 문화사</div>'
                '<a href="/id/2"><dl><dt>04. 조선 왕조의 궁 궐</dt>'
                '<dd>' + "광해군은 인경궁(仁慶宮)을 지었다는 내용 " * 6 + '</dd></dl></a></section>')
        with unittest.mock.patch.object(src_mod, "_get", lambda *a, **k: page), \
                unittest.mock.patch.object(src_mod, "historynet_body", lambda p: "본문 " * 200):
            docs = src_mod.fetch_historynet("인경궁", log=lambda *_: None)
        titles = [d["title"] for d in docs]
        self.assertIn("04. 조선 왕조의 궁 궐", titles)
        self.assertNotIn("쌍성총관부의 설치와 수복", titles)

    def test_collect_title_is_not_overwritten_by_source_title(self):
        """자료 수집이 주제를 바꾸지 않는다 — 인경궁 → (전) 쌍성총관부."""
        def fake_search(lang, q, limit=4):
            return ["인경궁"] if q == "인경궁" else []

        def fake_extract(lang, title):
            return {"title": title, "text": "인경궁 본문 " * 40}

        hn_doc = {"site": "우리역사넷", "title": "쌍성총관부의 설치와 수복", "url": "u",
                  "label": "사료로 본 한국사", "text": "내용 " * 100}
        with unittest.mock.patch.object(src_mod, "fetch_namu", lambda *a, **k: None), \
                unittest.mock.patch.object(src_mod, "fetch_historynet", lambda *a, **k: [hn_doc]), \
                unittest.mock.patch.object(src_mod, "wiki_search", fake_search), \
                unittest.mock.patch.object(src_mod, "wiki_extract", fake_extract), \
                unittest.mock.patch.object(src_mod, "wiki_langlink", lambda *a, **k: ""):
            d = src_mod.collect(self.TOPIC, log=lambda *_: None)
        self.assertEqual(d["title"], "인경궁")
        self.assertEqual(d["keyword"], self.TOPIC)

    def test_doc_plan_prompt_states_the_topic(self):
        p = script_mod._plan_prompt("자료 본문", self.TOPIC, 5, 25, "",
                                    "", "history", "")
        self.assertIn("[주제 — 반드시 이 주제로 만든다]", p)
        self.assertIn("인경궁", p)

    def test_server_passes_job_input_as_topic(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('topic_text = str(job.input or data.get("title") or "").strip()', src)


# ================================================================== 4. 잘듣세 세계사 필터
class JaldeutseFilterTest(unittest.TestCase):
    VIDEOS = [
        {"videoId": "du", "title": "🌕잘 때 듣는 [듄]1만 년의 세계관 완벽 정리 | 듄 3 메시아 보기 전 필수 시청"},
        {"videoId": "baek", "title": "🌔한 번에 듣는 백년전쟁 116년 | 왕들의 집안싸움부터 잔 다르크의 최후까지"},
        {"videoId": "100", "title": "🌓100일의 거짓말 | 드라마보다 더 극적인 경성과 독립운동 이야기"},
        {"videoId": "gogu", "title": "🌒 한 번에 듣는 고구려 700년 | 주몽부터 광개토대왕·을지문덕·연개소문까지"},
        {"videoId": "yeongjo", "title": "🌑영조는 왜 아들을 죽였나? 조선 왕실 최대의 비극 | 잘 때 듣는 한국사"},
        {"videoId": "athen", "title": "🌘권력은 누구의 손에 있는가? |아테네 민주정부터 냉전 붕괴까지 2500년 이야기"},
        {"videoId": "nietz", "title": "🌙성우 이지선 낭독 | 가장 처절했던 철학자 니체 일대기 풀버전"},
        {"videoId": "silla", "title": "🌙성우 이지선 낭독 | 드라마보다 더 재미있는 신라 1000년 풀스토리"},
        {"videoId": "troia", "title": "🌙성우 이지선 낭독 | 영화보다 10배 재밌는 트로이 전쟁과 오디세이 완결판"},
    ]

    def test_dune_is_not_history(self):
        c = yt_mod.classify_title(self.VIDEOS[0]["title"])
        self.assertTrue(c["non_history"])
        self.assertFalse(yt_mod.is_history_title(self.VIDEOS[0]["title"], category="세계사"))
        self.assertFalse(yt_mod.is_history_title(self.VIDEOS[0]["title"], category=""))

    def test_world_category_picks_world_history_not_korea(self):
        picked = yt_mod.pick_unused("", limit=3, videos=self.VIDEOS, category="세계사",
                                    path=os.devnull)
        ids = [v["videoId"] for v in picked]
        self.assertEqual(ids[0], "baek")
        self.assertNotIn("gogu", ids)
        self.assertNotIn("100", ids)
        self.assertNotIn("du", ids)
        self.assertNotIn("nietz", ids)

    def test_korea_category_picks_korea_history(self):
        picked = yt_mod.pick_unused("", limit=2, videos=self.VIDEOS, category="한국사",
                                    path=os.devnull)
        ids = [v["videoId"] for v in picked]
        self.assertEqual(ids, ["100", "gogu"])

    def test_no_category_still_skips_non_history(self):
        picked = yt_mod.pick_unused("", limit=3, videos=self.VIDEOS, category="",
                                    path=os.devnull)
        ids = [v["videoId"] for v in picked]
        self.assertNotIn("du", ids)
        self.assertNotIn("nietz", ids)
        self.assertEqual(ids[0], "baek")

    def test_request_url_carries_category(self):
        res = yt_mod.request_url("잘듣세", "jaldeutse", videos=self.VIDEOS, category="세계사",
                                 path=os.devnull)
        self.assertTrue(res["ok"])
        self.assertEqual(res["videoId"], "baek")

    def test_category_label_world_is_understood(self):
        self.assertEqual(topics_mod.normalize_category("세계사"), "world")
        self.assertEqual(topics_mod.normalize_category("한국사"), "korea_history")
        self.assertTrue(topics_mod.is_category("세계사"))
        self.assertEqual(topics_mod.detect_category("인경궁 — 광해군이 세우고 인조가 헐어버린 비운의 궁궐"),
                         "korea_history")
        self.assertEqual(topics_mod.detect_category("처음 보는 주제"), "")

    def test_remote_command_category_world_flows_into_request(self):
        c = rc.normalize({"id": "j1", "kind": "auto_batch", "source": "jaldeutse",
                          "category": "세계사", "approved": True})
        req = rc.build_request(c)
        self.assertEqual(req["category"], "세계사")
        self.assertEqual(topics_mod.normalize_category(req["category"]), "world")


# ================================================================== 5. 한국사 복식·건축 고증
class KoreaCostumeGuardTest(unittest.TestCase):
    def setUp(self):
        img_mod.set_look("cinematic")

    def tearDown(self):
        img_mod.set_look("cinematic")

    def _scene(self):
        return {"heading": "인경궁", "keyword_ko": "인경궁 광해군",
                "keyword_en": "Ingyeonggung palace",
                "imagePromptEn": "the year 1615 in Joseon Korea, Ingyeonggung palace construction "
                                 "site, King Gwanghaegun supervising workers, tiled roof palace building",
                "category": "korea_history"}

    def test_korea_scene_prompt_has_hanbok_and_hanok(self):
        p = img_mod.free_ai_prompt(self._scene(), 0, "korea_history")
        for w in ("hanbok", "jeogori", "chima", "hanok", "giwa", "period Korean hairstyle"):
            self.assertIn(w, p, w)

    def test_korea_scene_negative_blocks_anime_and_modern(self):
        p = img_mod.free_ai_prompt(self._scene(), 0, "korea_history").lower()
        neg = p.split("no western hats")[-1]
        for w in ("anime girl", "modern clothes", "modern hairstyle", "idol",
                  "western dress", "chinese hanfu", "kimono"):
            self.assertIn(w, neg, w)

    def test_person_scene_keeps_korean_costume(self):
        sc = {"heading": "광해군", "keyword_ko": "광해군 인경궁",
              "imagePromptEn": "King Gwanghaegun supervising palace construction workers"}
        for i in (0, 4):
            p = img_mod.free_ai_prompt(sc, i, "")
            self.assertIn("hanbok", p)
            self.assertIn("anime girl", p)
            self.assertIn("modern hairstyle", p)
            self.assertLessEqual(len(p), img_mod.PERSON_PROMPT_LIMIT)

    def test_korean_only_keywords_are_detected_as_korea(self):
        sc = {"heading": "궁녀", "keyword_ko": "조선 궁녀", "keyword_en": "court lady",
              "imagePromptEn": "a court lady walking in a palace courtyard"}
        p = img_mod.free_ai_prompt(sc, 0, "")
        self.assertIn("hanbok", p)
        self.assertIn("no kimono", p)

    def test_world_scene_has_no_korea_costume_guard(self):
        p = img_mod.free_ai_prompt({"heading": "로마", "keyword_ko": "로마 원로원",
                                    "imagePromptEn": "Roman forum at noon, senators in togas"}, 0)
        self.assertNotIn("hanbok", p)
        self.assertNotIn("anime girl", p)

    def test_paid_scene_prompt_adds_korean_costume(self):
        sc = {"heading": "광해군", "keyword_ko": "광해군", "category": "korea_history",
              "imagePromptEn": "the year 1615 in Joseon Korea, King Gwanghaegun at the palace gate"}
        p = img_mod.scene_prompt(sc, 0, "korea_history")
        self.assertIn("hanbok", p)
        self.assertIn("anime girl", p)
        self.assertIn("no kimono", p)

    def test_script_rule_mentions_costume_guard(self):
        src = script_mod._plan_prompt("자료", "인경궁", 5, 25, "korea_history", "", "history", "")
        self.assertIn("한국사 복식", src)
        self.assertIn("기모노", src)
        self.assertIn("애니풍 소녀", src)


if __name__ == "__main__":
    unittest.main()
