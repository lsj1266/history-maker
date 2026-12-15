# -*- coding: utf-8 -*-
"""v2.2.6 — e북(텍스트·캡처) 재창작 · 우리역사넷 수집 · 성우 말투/노란딱지 규칙 테스트."""
import base64
import importlib.util
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import ebook, script, sources, topics  # noqa: E402
from engine import images as img_mod  # noqa: E402


def load_server(name="srv_ebook"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


srv = load_server()


def png_bytes(w=2, h=2):
    """진짜 PNG 1장 (헤더 검사용)."""
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))

    def chunk(t, data):
        return (struct.pack(">I", len(data)) + t + data
                + struct.pack(">I", zlib.crc32(t + data) & 0xffffffff))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


PNG = png_bytes()
PNG_B64 = base64.b64encode(PNG).decode("ascii")
PNG_URL = "data:image/png;base64," + PNG_B64
JPEG_B64 = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 64).decode("ascii")


class FakeGemini:
    """Gemini 대신 — 프롬프트와 이미지를 그대로 보관한다."""

    def __init__(self, reply="{}", scenes=None):
        self.reply = reply
        self.prompt = ""
        self.prompts = []
        self.images = None
        self.calls = 0

    def generate(self, prompt, **kw):
        self.calls += 1
        self.prompt = prompt
        self.prompts.append(prompt)
        return self.reply

    def generate_with_images(self, prompt, images, **kw):
        self.calls += 1
        self.prompt = prompt
        self.prompts.append(prompt)
        self.images = images
        return self.reply


class ImageNormalizeTest(unittest.TestCase):
    """캡처(base64) 검사 — 실제로 이미지인지, 몇 장까지 되는지."""

    def test_data_url_png(self):
        got = ebook.normalize_images([PNG_URL])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["mime"], "image/png")
        self.assertEqual(base64.b64decode(got[0]["b64"]), PNG)

    def test_bare_base64_jpeg(self):
        got = ebook.normalize_images([{"name": "p.jpg", "data": JPEG_B64}])
        self.assertEqual(got[0]["mime"], "image/jpeg")
        self.assertEqual(got[0]["name"], "p.jpg")

    def test_rejects_non_image(self):
        bad = base64.b64encode("이건 그림이 아니에요".encode("utf-8")).decode("ascii")
        with self.assertRaises(ebook.EbookError) as ctx:
            ebook.normalize_images([bad])
        self.assertIn("이미지", str(ctx.exception))

    def test_rejects_garbage_base64(self):
        with self.assertRaises(ebook.EbookError):
            ebook.normalize_images(["@@@@not-base64@@@@"])

    def test_limit_ten(self):
        with self.assertRaises(ebook.EbookError) as ctx:
            ebook.normalize_images([PNG_URL] * 11)
        self.assertIn("10장", str(ctx.exception))

    def test_empty_is_empty(self):
        self.assertEqual(ebook.normalize_images([]), [])
        self.assertEqual(ebook.normalize_images(None), [])


class HasMaterialTest(unittest.TestCase):
    def test_has(self):
        self.assertFalse(ebook.has_material({}))
        self.assertFalse(ebook.has_material({"text": "  ", "images": []}))
        self.assertTrue(ebook.has_material({"text": "계유정난"}))
        self.assertTrue(ebook.has_material({"images": [{"b64": PNG_B64}]}))


class ExtractFactsTest(unittest.TestCase):
    REPLY = """{"topic": "계유정난", "era": "조선 전기",
    "facts": ["1453년 수양대군이 김종서를 제거하고 권력을 잡았다", "단종은 1455년 왕위를 넘겼다"],
    "timeline": [{"when": "1453", "what": "계유정난"}, {"when": "1455", "what": "단종 양위"}],
    "people": ["수양대군(세조)", "김종서(좌의정)"],
    "conflict": "어린 단종을 둘러싼 왕권 다툼",
    "turning_point": "김종서가 사망한 밤",
    "search_keys": ["계유정난", "단종"]}"""

    def test_structure_and_no_copy_rule(self):
        g = FakeGemini(self.REPLY)
        st = ebook.extract_facts(g, text="책에서 베낀 듯한 아무 문장", log=lambda *_: None)
        self.assertEqual(st["topic"], "계유정난")
        self.assertEqual(len(st["facts"]), 2)
        self.assertEqual(st["timeline"][0]["when"], "1453")
        self.assertIn("김종서", " ".join(st["people"]))
        # 원문 복사 금지 지시가 프롬프트에 반드시 들어간다
        self.assertIn("원문 문장을 그대로 옮겨 적지 않는다", g.prompt)
        self.assertIn("한 문장도 베끼지 않는다", g.prompt)
        self.assertIn("캡처", g.prompt)

    def test_images_go_through_vision(self):
        g = FakeGemini(self.REPLY)
        imgs = ebook.normalize_images([PNG_URL])
        ebook.extract_facts(g, text="", images=imgs, log=lambda *_: None)
        self.assertIsNotNone(g.images)
        self.assertEqual(g.images[0]["mime"], "image/png")
        self.assertIn("이미지 1장", g.prompt)

    def test_broken_json_is_tolerated(self):
        g = FakeGemini('```json\n{"topic": "계유정난", "facts": ["1453"],}\n```')
        st = ebook.extract_facts(g, text="자료", log=lambda *_: None)
        self.assertEqual(len(st["facts"]), 1)
        self.assertEqual(st["topic"], "계유정난")

    def test_no_material(self):
        g = FakeGemini(self.REPLY)
        st = ebook.extract_facts(g, text="", images=[], log=lambda *_: None)
        self.assertEqual(st["facts"], [])
        self.assertEqual(g.calls, 0)


class FactsTextTest(unittest.TestCase):
    def test_block_keeps_facts_and_marks_rule(self):
        st = {"topic": "계유정난", "era": "조선 전기", "facts": ["1453년 정변"],
              "timeline": [{"when": "1453", "what": "계유정난"}], "people": ["수양대군"],
              "conflict": "왕권 다툼", "turning_point": "김종서 제거"}
        t = ebook.facts_text(st)
        self.assertIn("1453년 정변", t)
        self.assertIn("1453 — 계유정난", t)
        self.assertIn("원문의 문장·표현·비유는 쓰지 않는다", t)

    def test_topic_of(self):
        self.assertEqual(ebook.topic_of({"topic": "계유정난"}), "계유정난")
        self.assertEqual(ebook.topic_of({"search_keys": ["단종"]}), "단종")
        self.assertEqual(ebook.topic_of({}, fallback="조선"), "조선")


class RewriteRuleTest(unittest.TestCase):
    def test_rewrite_text(self):
        r = ebook.REWRITE
        self.assertIn("원문의 문장·표현·비유·수사·문단 구성", r)
        self.assertIn("한 문장도 옮겨 적지 않는다", r)
        self.assertIn("공공 사료", r)

    def test_plan_scenes_injects_rules(self):
        g = FakeGemini('{"title":"계유정난","hook":"그날 밤","scenes":['
                       '{"heading":"1","keyword_ko":"계유정난","keyword_en":"coup",'
                       '"imagePromptEn":"a dark palace","shot":"wide"},'
                       '{"heading":"2","keyword_ko":"단종","keyword_en":"king",'
                       '"imagePromptEn":"a boy king","shot":"medium"}]}')
        script.plan_scenes(g, "자료", "계유정난", 5, 2, log=lambda *_: None,
                           extra_rules=ebook.REWRITE)
        self.assertIn("참고 자료 재창작 규칙", g.prompt)
        self.assertIn("유혈(gore)", g.prompt)        # 그림 프롬프트에 유혈 금지
        self.assertIn("피(blood)", g.prompt)
        self.assertIn("총구", g.prompt)

    def test_write_scenes_injects_rules(self):
        g = FakeGemini("[장면: 계유정난 | coup]\n밤이 깊었습니다. 성 안은 조용했습니다.\n"
                       "[장면: 단종 | king]\n어린 왕은 창가에 서 있었습니다.")
        plan = {"title": "계유정난", "hook": "그날 밤", "category": "korea_case",
                "scenes": [{"no": 1, "heading": "정변", "keyword_ko": "계유정난",
                            "keyword_en": "coup", "imagePromptEn": "", "shot": ""},
                           {"no": 2, "heading": "양위", "keyword_ko": "단종",
                            "keyword_en": "king", "imagePromptEn": "", "shot": ""}]}
        scenes = script.write_scenes(g, plan, "자료", 5, 40, log=lambda *_: None,
                                     extra_rules=ebook.REWRITE)
        self.assertEqual(len(scenes), 2)
        self.assertIn("참고 자료 재창작 규칙", g.prompt)


class StyleRuleTest(unittest.TestCase):
    """성우가 읽는 말투 + AI 티 제거 + 노란딱지 균형."""

    def test_voice_and_ai_tell_rules(self):
        s = script.STYLE
        self.assertIn("성우가 마이크 앞에서 읽는다", s)
        self.assertIn("논문체·번역투·보고서식 나열 금지", s)
        self.assertIn("역사의 소용돌이", s)          # 금지 목록에 있어야 한다
        self.assertIn("운명의 수레바퀴", s)
        self.assertIn("오늘날 우리에게 큰 울림을 줍니다", s)
        self.assertIn("교훈적 마무리 금지", s)
        self.assertIn("한자어를 남발하지 않는다", s)

    def test_yellow_tag_balance(self):
        s = script.STYLE
        self.assertIn("노란 딱지 회피", s)
        self.assertIn("방아쇠가 당겨지기 직전", s)     # 긴장감·서스펜스는 살린다
        self.assertIn("시신", s)
        self.assertIn("밋밋한 교과서체로 죽이면 안 된다", s)

    def test_image_negative_everywhere(self):
        p = img_mod.scene_prompt({"imagePromptEn": "a dark street"})
        for w in ("no blood", "no gore", "no corpses", "no visible graphic injury",
                  "no weapon pointed at the viewer"):
            self.assertIn(w, p)

    def test_guard_title_neutralizes(self):
        self.assertEqual(topics.guard_title("처참한 최후"), "비극적인 최후")
        self.assertEqual(topics.guard_title("끔찍한 밤"), "비극적인 밤")
        self.assertNotIn("피투성이", topics.guard_title("피투성이 그날"))


class HistorynetTest(unittest.TestCase):
    SEARCH = """
    <section class="searchWrap">
      <div class="ptit2">교과서 용어 해설 (1건)</div>
      <a href="/id/tg_003_1060?whereStr=x" >
        <dl><dt>반정</dt><dd>세조의 <b>계유정난</b>도 반정의 성격… </dd></dl>
      </a>
    </section>
    <section class="searchWrap">
      <div class="ptit2">신편 한국사 (8건)</div>
      <a href="/id/nh_001_0040_0040_0020?whereStr=x&amp;lang=ko" >
        <dl><dt>2) 조선 초기의 사회와 문화</dt><dd>세종대와 크게 변하지 않았으므로…</dd></dl>
      </a>
      <a href="/id/nh_001_0040_0040_0020?whereStr=y" >
        <dl><dt>중복</dt><dd>같은 경로</dd></dl>
      </a>
    </section>
    <section class="searchWrap">
      <div class="ptit2">사료로 본 한국사 (24건)</div>
      <a href="/id/hm_079_0010?whereStr=x">
        <dl><dt>수양 대군의 왕위 찬탈-계유정난</dt><dd>단종 원년…</dd></dl>
      </a>
    </section>
    <section class="searchWrap">
      <div class="ptit2">영상 책 이야기 (6건)</div>
      <a href="/id/ts_b30?whereStr=x"><dl><dt>영상</dt><dd>영상</dd></dl></a>
    </section>
    """

    PAGE = """
    <html><body>
      <nav>로그인 회원가입</nav>
      <section class="view_detail mt30">
        <div class="article">
          <h4>2) 조선 초기의 사회와 문화</h4>
          <p>　계유정난으로 수양대군은 정권과 병권을 모두 차지했다. 김종서를 비롯한 대신들이
          하루아침에 사라졌고, 조정은 숨을 죽였다. 이 정벌은 단종이 어린 나이에 왕위에 오른 뒤
          벌어진 권력 다툼의 결과였다. 당시 사람들은 누가 다음에 화를 입을지 알 수 없었다.</p>
          <p>　단종은 1455년 왕위를 넘겼고, 세조가 새 왕이 되었다. 이후 중앙과 지방의 통치기구가
          정비되었고, 법과 제도가 새로 정리되었다. 기록에는 그날 밤의 소요와 이후의 개혁이
          함께 남아 있다. 오늘날까지 연구자들은 그 변화의 의미를 두고 논쟁을 이어 간다.</p>
          <p>　이 시기 조선은 명과의 외교를 정리하고 국경을 굳혔다. 농민의 세금 제도와 군사 제도도
          손질되었다. 이러한 변화는 이후 수백 년 동안 이어진 통치의 틀이 되었다.</p>
        </div>
      </section>
      <footer>저작권 정책</footer>
    </body></html>
    """

    def test_parse_orders_by_label(self):
        items = sources.parse_historynet_search(self.SEARCH)
        self.assertTrue(items)
        self.assertEqual(items[0]["label"], "사료로 본 한국사")     # 사료 우선
        self.assertEqual(items[0]["path"], "/id/hm_079_0010")
        # 같은 경로는 한 번만
        paths = [i["path"] for i in items]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn("계유정난", "".join(i["title"] + i["snippet"] for i in items))

    def test_body_extracted_and_cleaned(self):
        body = sources.historynet_body(self.PAGE)
        self.assertIn("계유정난으로 수양대군은", body)
        self.assertNotIn("로그인", body)
        self.assertNotIn("저작권 정책", body)

    def test_fetch_uses_search_and_skips_failures(self):
        calls = []

        def fake_get(url, timeout=25, browser=False):
            calls.append(url)
            if "search/result.do" in url:
                return self.SEARCH
            return self.PAGE

        old = sources._get
        sources._get = fake_get
        try:
            docs = sources.fetch_historynet("계유정난", log=lambda *_: None, limit=3)
        finally:
            sources._get = old
        self.assertTrue(docs)
        self.assertTrue(all(d["site"].startswith("우리역사넷") for d in docs))
        self.assertIn("계유정난으로", docs[0]["text"])
        self.assertTrue(any("search/result.do" in c for c in calls))

    def test_fetch_network_error_is_safe(self):
        def boom(*a, **k):
            raise OSError("네트워크 없음")

        old = sources._get
        sources._get = boom
        try:
            self.assertEqual(sources.fetch_historynet("계유정난", log=lambda *_: None), [])
        finally:
            sources._get = old

    def test_collect_includes_historynet(self):
        """collect()가 우리역사넷 본문을 자료에 넣는다 (위키·나무위키가 모두 실패해도)."""
        doc = {"site": "우리역사넷(국사편찬위원회)", "title": "계유정난",
               "url": "https://contents.history.go.kr/id/nh_1", "label": "신편 한국사",
               "text": "1453년 수양대군이 정권을 잡았다."}
        old_hn, old_namu, old_wiki = sources.fetch_historynet, sources.fetch_namu, sources.wiki_search
        sources.fetch_historynet = lambda q, log=None: [doc]
        sources.fetch_namu = lambda *a, **k: None
        sources.wiki_search = lambda *a, **k: []
        try:
            data = sources.collect("계유정난", log=lambda *_: None)
        finally:
            sources.fetch_historynet, sources.fetch_namu, sources.wiki_search = old_hn, old_namu, old_wiki
        self.assertEqual(len(data["historynet"]), 1)
        self.assertIn("우리역사넷", sources.facts_text(data))
        self.assertEqual(data["title"], "계유정난")


class ServerRefTest(unittest.TestCase):
    """POST /api/start 본문의 참고 자료 처리."""

    def test_text_only(self):
        ref = srv._ref_material({"refText": "  계유정난 메모  "})
        self.assertEqual(ref["text"], "계유정난 메모")
        self.assertEqual(ref["images"], [])

    def test_images_only(self):
        ref = srv._ref_material({"refImages": [PNG_URL]})
        self.assertEqual(len(ref["images"]), 1)
        self.assertEqual(ref["images"][0]["mime"], "image/png")

    def test_none(self):
        self.assertEqual(srv._ref_material({}), {})
        self.assertEqual(srv._ref_material({"refText": "   "}), {})

    def test_bad_image_raises_korean_message(self):
        bad = base64.b64encode(b"not an image").decode("ascii")
        with self.assertRaises(ValueError) as ctx:
            srv._ref_material({"refImages": [bad]})
        self.assertIn("이미지", str(ctx.exception))

    def test_text_is_capped(self):
        ref = srv._ref_material({"refText": "가" * 30000})
        self.assertEqual(len(ref["text"]), ebook.MAX_TEXT_CHARS)


class IndexUiTest(unittest.TestCase):
    """화면에 참고 자료 입력 영역과 전송 코드가 실제로 있는지."""

    def setUp(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.html = f.read()

    def test_reference_card(self):
        self.assertIn("📖 참고 자료(e북 텍스트·캡처)로 대본 재창작", self.html)
        self.assertIn('id="refText"', self.html)
        self.assertIn('id="refFiles"', self.html)
        self.assertIn('id="refDrop"', self.html)
        self.assertIn('id="refThumbs"', self.html)
        self.assertIn("원문을 베끼지 않고", self.html)
        self.assertIn("1~10장", self.html)

    def test_start_sends_reference(self):
        self.assertIn("refText: ref.refText", self.html)
        self.assertIn("refImages: ref.refImages", self.html)
        self.assertIn("const REF_MAX = 10", self.html)

    def test_version_placeholder(self):
        self.assertIn("{{VERSION}}", self.html)


def _asked_scenes(prompt):
    """설계도 프롬프트에서 '총 N개 장면'을 읽는다."""
    m = re.search(r"총\s*(\d+)\s*개\s*장면", str(prompt or ""))
    return int(m.group(1)) if m else 0


def _asked_lines(prompt):
    """집필 프롬프트의 '[이번에 쓸 장면]' 줄 수를 센다."""
    if "[이번에 쓸 장면]" not in str(prompt or ""):
        return 0
    body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
    return len(re.findall(r"^\s*\d+\.\s", body, re.M))


class PipelineRefTest(unittest.TestCase):
    """참고 자료가 파이프라인에 실제로 걸리는지 — 추출 → 설계도 → 집필까지."""

    STRUCT = '{"topic": "계유정난", "era": "조선 전기", "facts": ["1453년 수양대군이 정변을 일으켰다"],' \
             ' "timeline": [{"when": "1453", "what": "계유정난"}], "people": ["김종서"],' \
             ' "conflict": "어린 왕을 둘러싼 권력 다툼", "search_keys": ["계유정난", "단종"]}'
    OUTLINE = ('{"title": "하룻밤에 바뀐 조정", "hook": "그 밤, 누구도 잠들지 못했습니다",'
               ' "scenes": [{"heading": "정변", "keyword_ko": "계유정난", "keyword_en": "coup",'
               ' "shot": "wide", "imagePromptEn": "dark palace courtyard"},'
               ' {"heading": "양위", "keyword_ko": "단종", "keyword_en": "king",'
               ' "shot": "medium", "imagePromptEn": "a boy king in shadow"}]}')
    SCRIPT = ("[장면: 계유정난 | coup]\n밤이 깊었습니다. 성 안이 조용했습니다.\n"
              "[장면: 단종 | king]\n어린 왕은 창가에 서 있었습니다.")

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._gm, self._cl, self._img = srv.script_mod.Gemini, srv.collect_for_job, srv.img_mod.build_image_plan
        self._root, self._ls = srv.util.OUTPUT_ROOT, srv.util.load_settings
        self.prompts = []
        outer = self

        class Fake:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                outer.prompts.append(prompt)
                if "역사적 사실만" in prompt and "JSON" in prompt:
                    return outer.STRUCT
                if "설계도" in prompt:
                    # v2.3.3 — 요청한 장면 수만큼 설계도를 준다(모자라면 앱이 다시 요청한다)
                    n = _asked_scenes(prompt) or 2
                    scenes = [{"heading": "장면 %d" % (i + 1), "keyword_ko": "계유정난",
                               "keyword_en": "coup %d" % (i + 1), "shot": "wide",
                               "imagePromptEn": "dark palace courtyard %d" % (i + 1)}
                              for i in range(n)]
                    return json.dumps({"title": "하룻밤에 바뀐 조정", "hook": "그 밤, 누구도 잠들지 못했습니다",
                                       "scenes": scenes}, ensure_ascii=False)
                # 대본 — 요청한 장면 수만큼, 장면마다 완결된 문장으로
                n = _asked_lines(prompt) or 2
                blocks = []
                for i in range(n):
                    # v2.3.11 — 장면당 62자 안팎(실측 5.6자/초 기준 12초 장면)이어야 점검을 통과한다
                    blocks.append("[장면: 장면 %d | coup %d]\n밤이 깊었습니다. 성 안이 조용했습니다. "
                                  "등불 하나가 바람에 흔들렸습니다. 그리고 새벽 세 시, 성문이 열렸습니다."
                                  % (i + 1, i + 1))
                return "\n\n".join(blocks)

            def generate_with_images(self, prompt, images, **kw):
                outer.prompts.append(prompt + " [IMAGE:%d]" % len(images))
                return outer.STRUCT

        srv.script_mod.Gemini = Fake
        srv.collect_for_job = lambda *a, **k: {
            "title": "계유정난", "ko": "계유정난은 1453년 일어난 정변이다.", "en": "",
            "pages": [{"site": "위키백과(한국어)", "title": "계유정난", "url": "https://ko.wikipedia.org/x"}],
            "image_queries": ["계유정난"]}

        def stop(*a, **k):
            raise RuntimeError("STOP-AFTER-SCRIPT")

        srv.img_mod.build_image_plan = stop
        srv.util.OUTPUT_ROOT = self.tmp
        srv.util.load_settings = lambda: {"geminiKeys": ["fake-key"], "sceneSec": 12,
                                          "imageEngine": "free", "veoOpening": False,
                                          "bgmVolume": 0.11, "autoUpdate": False, "remoteCmd": False}

    def tearDown(self):
        srv.script_mod.Gemini = self._gm
        srv.collect_for_job = self._cl
        srv.img_mod.build_image_plan = self._img
        srv.util.OUTPUT_ROOT = self._root
        srv.util.load_settings = self._ls
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, ref, topic=""):
        job = srv.Job(topic, 5)
        job.base = {"ref": ref, "shorts": False, "sceneSec": 12, "keywords": []}
        srv.run_pipeline(job)
        return job

    def test_text_and_image_reference(self):
        ref = {"text": "책에서 본 계유정난 메모",
               "images": ebook.normalize_images([PNG_URL])}
        job = self._run(ref)
        self.assertEqual(job.status, "error")
        self.assertIn("STOP-AFTER-SCRIPT", job.error)
        # 캡처가 Gemini Vision으로 전달됐다
        self.assertTrue(any("[IMAGE:1]" in p for p in self.prompts))
        # 원문 복사 금지 + 재창작 규칙이 설계도·집필 프롬프트에 들어갔다
        self.assertTrue(any("원문 문장을 그대로 옮겨 적지 않는다" in p for p in self.prompts))
        self.assertTrue(any("참고 자료 재창작 규칙" in p for p in self.prompts))
        # 뽑은 사실이 대본 프롬프트에 들어갔다
        self.assertTrue(any("1453년 수양대군이 정변을 일으켰다" in p for p in self.prompts))
        # 주제를 비웠해도 자료에서 주제를 잡았다
        self.assertEqual(job.input, "계유정난")
        self.assertIn(job.result.get("title"), ("하룻밤에 바뀐 조정", "계유정난", ""))

    def test_no_reference_keeps_old_prompt(self):
        job = self._run({}, topic="계유정난")
        self.assertEqual(job.status, "error")
        self.assertFalse(any("참고 자료 재창작 규칙" in p for p in self.prompts))


class VisionPayloadTest(unittest.TestCase):
    """Gemini Vision 요청에 이미지(inline_data)가 실제로 들어가는지 — 전송 직전 가로채서 본다."""

    def test_inline_data_in_payload(self):
        seen = {}

        def fake_http(url, payload=None, timeout=180):
            seen["payload"] = payload
            return {"candidates": [{"content": {"parts": [{"text": "{\"facts\": [\"1453\"]}"}]}}]}

        old = script._http
        script._http = fake_http
        try:
            g = script.Gemini(["fake-key"], log=lambda *_: None)
            g.models = ["gemini-2.5-flash"]
            out = g.generate_with_images("이 캡처에서 사실만 뽑아라",
                                         ebook.normalize_images([PNG_URL]))
        finally:
            script._http = old
        self.assertIn("1453", out)
        parts = seen["payload"]["contents"][0]["parts"]
        self.assertEqual(parts[0]["text"], "이 캡처에서 사실만 뽑아라")
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "image/png")
        self.assertTrue(parts[1]["inline_data"]["data"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
