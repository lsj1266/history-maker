# -*- coding: utf-8 -*-
"""v2.3.40 — 🛠 설정창·키 저장 버그 수리 (상단 알약 클릭 → 설정 모달 · 저장된 키 표시 · 토큰 보호).

성재님 2026-12-23 19:29~19:32 — "눌러도 아무것도안떠" · "이거 이미 넣는데 자꾸넣으라고해"
  · 집 PC 화면: {v2.3.39 자동 업데이트 켜짐 · 원격 명령 대기 중 · 유튜브 미연결 · API 키}

원인
 ① v2.3.34 index.html 이 essay 분기를 넣으며 go.textContent 삼항식 끝 괄호를 하나 더 닫았다
    → 인라인 <script> 전체가 SyntaxError 로 아예 실행되지 않음
    → openSettings() 가 정의되지 않아 알약을 눌러도 무반응 · 알약은 HTML 기본값(빨간불) 그대로.
 ② 같은 커밋에서 updateTimeHint() 의 isEssay 분기가 `const bh` 보다 위에서 bh 를 써 TDZ ReferenceError.
 ③ 설정창이 저장된 키를 '가린 값(AIzaSy…abcd)' 그대로 입력칸에 채워 두어, 저장을 누르면
    가린 문자열이 실제 키를 덮어쓸 수 있었다.
 ④ 상단 'API 키' 알약이 무료 Gemini 키만 보고 판단 → Typecast·Pixabay 등 다른 키가 있어도 빨간불.
 ⑤ 자동 업데이트 보호 목록에 모드별 youtube_token_*.json 이 빠져 있었다.

    python -m unittest tests.test_v2340 -v
"""
import importlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import updater as updater_mod    # noqa: E402
from engine import util                      # noqa: E402
from engine import version as version_mod    # noqa: E402


def _html():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        return f.read()


def _script():
    return re.search(r"<script[^>]*>(.*?)</script>", _html(), re.S).group(1)


def _server():
    return importlib.import_module("서버")


class JsParseTest(unittest.TestCase):
    """① 인라인 스크립트가 문법 오류 없이 파싱되고, 예전 두 결함이 다시 생기지 않는다."""

    def test_inline_script_has_no_syntax_error(self):
        src = _script()
        try:
            import quickjs
        except Exception:
            quickjs = None
        if quickjs is not None:
            try:
                quickjs.Context().eval("(function(){" + src + "\n})")
            except Exception as e:
                self.fail("index.html 인라인 스크립트 문법 오류: %s" % e)

    def test_go_textcontent_ternary_parens_balanced(self):
        lines = _html().splitlines()
        hit = [l for l in lines if "if(go) go.textContent = isSleep() ?" in l]
        self.assertEqual(len(hit), 1, "go.textContent 줄이 하나여야 합니다")
        line = hit[0]
        self.assertEqual(line.count("("), line.count(")"),
                         "go.textContent 삼항식 괄호 불균형(예전 v2.3.34 회귀): " + line)

    def test_update_time_hint_bh_declared_before_use(self):
        src = _script()
        start = src.index("function updateTimeHint(){")
        end = src.index("async function previewCost()", start)
        body = src[start:end]
        decl = body.index("const bh = document.getElementById('bigHint');")
        first_use = body.index("bh.textContent")
        self.assertLess(decl, first_use, "updateTimeHint 의 const bh 가 사용보다 먼저여야 합니다(TDZ)")

    def test_open_settings_opens_mask_first_and_guards(self):
        html = _html()
        self.assertIn(".mask.on{display:flex}", html)
        m = re.search(r"function openSettings\(\)\{(.*?)\n\}", _html(), re.S)
        self.assertTrue(m, "openSettings 함수가 있어야 합니다")
        body = m.group(1)
        self.assertLess(body.index("classList.add('on')"), body.index("previewCost()"))
        self.assertIn("try{ previewCost(); }catch(e){}", body)
        self.assertIn("renderYt(yt)", body)

    def test_pill_click_handlers_present(self):
        html = _html()
        for i in ("keyPill", "ytPill", "rcPill", "verPill"):
            m = re.search(r'<div class="pill" id="%s"[^>]*onclick="openSettings\(\)"' % i, html)
            self.assertTrue(m, i)
        self.assertIn('onclick="openSettings()">🔑 API 키·유튜브 연결</a>', html)
        self.assertEqual(html.count('onclick="openSettings()"'), 7)
        for i in ("keyPill", "ytPill", "rcPill", "verPill", "mask"):
            self.assertIn('id="%s"' % i, html)


class KeyUiTest(unittest.TestCase):
    """③④ 저장된 키를 가린 값으로 다시 저장하지 않고, 알약이 저장 상태를 정직하게 표시한다."""

    def test_keys_box_not_prefilled_with_masked_values(self):
        html = _html()
        self.assertNotIn("document.getElementById('keysBox').value = s.keys", html)
        self.assertIn("function renderKeyStatus(s)", html)
        self.assertIn("(저장됨 — 바꿀 때만 새 키를 넣어 주세요)", html)
        self.assertIn("function renderKeyPill(s)", html)
        self.assertIn("function clearKeys()", html)
        self.assertIn("키 지우기", html)

    def test_save_keys_skips_masked_and_empty(self):
        src = _script()
        start = src.index("async function saveKeys(){")
        end = src.index("async function clearKeys()", start)
        body = src[start:end]
        self.assertIn("k.indexOf('…')<0", body)
        self.assertIn("if(!keys.length)", body)
        self.assertIn("renderKeyPill", body)
        self.assertIn("renderKeyStatus", body)

    def test_render_key_pill_states(self):
        src = _script()
        start = src.index("function renderKeyPill(s){")
        end = src.index("function renderKeyStatus(s)", start)
        body = src[start:end]
        self.assertIn("s.hasAnyKey", body)
        self.assertIn("dot wait", body)
        self.assertIn("'dot on'", body)
        self.assertIn("키 ${n}개 연결됨", body)

    def test_stock_pill_not_red_when_other_keys_only(self):
        srv = _server()
        s = {"geminiKeys": [], "typecastKey": "tc_x", "pixabayKey": "pb_x"}
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "", "TYPECAST_API_KEY": ""}):
            self.assertFalse(srv._has_any_key({"geminiKeys": []}))
            self.assertTrue(srv._has_any_key(s))
            summary = srv._key_summary(s)
            self.assertIn("Typecast", summary)
            self.assertIn("Pixabay", summary)
            self.assertNotIn("pb_x", summary)
            self.assertNotIn("tc_x", summary)
            with_free = srv._key_summary({"geminiKeys": ["AIzaaaaaaaaaaaaaaaa"]})
            self.assertEqual(with_free, "무료 Gemini 1개")


class StatePayloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2340_")
        self.srv = _server()
        self.sp = os.path.join(self.tmp, "설정.json")
        self.old = util.SETTINGS_PATH
        util.SETTINGS_PATH = self.sp

    def tearDown(self):
        util.SETTINGS_PATH = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_payload_has_any_key_and_summary(self):
        util.write_json(self.sp, {"mode": "history",
                                  "geminiKeys": ["AIzaSyFAKE1234567890abcdef"],
                                  "typecastKey": "tc_fake_1234567890",
                                  "pixabayKey": "12345678-aaaa"})
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "", "TYPECAST_API_KEY": ""}):
            st = self.srv.state_payload()
        self.assertTrue(st["hasKey"])
        self.assertEqual(st["keyCount"], 1)
        self.assertTrue(st["hasAnyKey"])
        self.assertIn("무료 Gemini 1개", st["keySummary"])
        self.assertIn("Typecast", st["keySummary"])
        self.assertIn("Pixabay", st["keySummary"])
        self.assertNotIn("AIzaSyFAKE1234567890abcdef", json.dumps(st, ensure_ascii=False))

    def test_state_payload_other_keys_no_free(self):
        util.write_json(self.sp, {"mode": "history", "geminiKeys": [], "pixabayKey": "pb"})
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "", "TYPECAST_API_KEY": ""}):
            st = self.srv.state_payload()
        self.assertFalse(st["hasKey"])
        self.assertTrue(st["hasAnyKey"])
        self.assertEqual(st["keySummary"], "Pixabay")

    def test_state_payload_no_keys(self):
        util.write_json(self.sp, {"mode": "history"})
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "", "TYPECAST_API_KEY": ""}):
            st = self.srv.state_payload()
        self.assertFalse(st["hasKey"])
        self.assertFalse(st["hasAnyKey"])
        self.assertEqual(st["keySummary"], "")


class ApiKeysMaskedTest(unittest.TestCase):
    """/api/keys 가 가린 값('…')을 실제 키로 저장하지 않는다 — HTTP 로 확인."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2340k_")
        spec = importlib.util.spec_from_file_location("srv_2340k", os.path.join(ROOT, "서버.py"))
        self.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.srv)
        self.srv.util.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        self.srv._validate_keys = lambda keys: [{"key": util.mask_key(k), "ok": False,
                                                  "error": "가짜 검증"} for k in keys]
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.srv.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path, body):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path),
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def test_masked_values_are_ignored(self):
        real = "AIzaSyREALKEY1234567890abcd"
        self.srv.util.write_json(self.srv.util.SETTINGS_PATH, {"geminiKeys": [real]})
        out = self._post("/api/keys", {"keys": "AIzaSy…abcd\nAIzaSyOther…wxyz"})
        self.assertEqual(out["count"], 0)
        saved = self.srv.util.read_json(self.srv.util.SETTINGS_PATH, {})
        self.assertEqual(saved.get("geminiKeys"), [])
        # 진짜 키는 그대로 저장된다
        out2 = self._post("/api/keys", {"keys": real})
        self.assertEqual(out2["count"], 1)
        saved = self.srv.util.read_json(self.srv.util.SETTINGS_PATH, {})
        self.assertEqual(saved.get("geminiKeys"), [real])


class UpdateProtectionTest(unittest.TestCase):
    """⑤ 자동 업데이트·배포 ZIP 이 모드별 토큰·설정을 절대 덮어쓰지 않는다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2340u_")
        self.base = os.path.join(self.tmp, "app")
        os.makedirs(os.path.join(self.base, "engine"))
        for rel, data in {
            "설정.json": b'{"geminiKeys":["SECRET"]}',
            "client_secrets.json": b'{"old":1}',
            "youtube_token_history.json": b'{"refresh_token":"H"}',
            "youtube_token_health.json": b'{"refresh_token":"HLTH"}',
            "youtube_token_essay.json": b'{"refresh_token":"ES"}',
            "client_secrets_old.json": b'{"old":2}',
            ".auto_state.json": b'{"homeOffset":7}',
            ".history_topics": b"topic",
            "내목소리/내목소리.wav": b"RIFF",
            ".yt_story/x.json": b"{}",
            "서버.py": b"old server",
        }.items():
            p = os.path.join(self.base, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_is_protected_covers_mode_tokens(self):
        for rel in ("설정.json", "client_secrets.json", "youtube_token_history.json",
                    "youtube_token_story.json", "youtube_token_health.json",
                    "youtube_token_essay.json", "client_secrets_2.json",
                    ".auto_state.json", ".history_topics",
                    "내목소리/a.wav", ".yt_story/a.json"):
            self.assertTrue(updater_mod._is_protected(rel), rel)
        self.assertFalse(updater_mod._is_protected("index.html"))
        self.assertFalse(updater_mod._is_protected("engine/version.py"))

    def test_apply_zip_never_overwrites_tokens_or_settings(self):
        z = os.path.join(self.tmp, "u.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("히스토리메이커/서버.py", b"new server")
            zf.writestr("히스토리메이커/설정.json", b'{"geminiKeys":["HACK"]}')
            zf.writestr("히스토리메이커/client_secrets.json", b"hack")
            zf.writestr("히스토리메이커/youtube_token_health.json", b"hack")
            zf.writestr("히스토리메이커/youtube_token_essay.json", b"hack")
            zf.writestr("히스토리메이커/client_secrets_old.json", b"hack")
            zf.writestr("히스토리메이커/내목소리/내목소리.wav", b"hack")
            zf.writestr("히스토리메이커/.auto_state.json", b"{}")
        res = updater_mod.apply_zip(z, base=self.base, expected_version="2.3.40")

        def read(rel):
            with open(os.path.join(self.base, *rel.split("/")), "rb") as f:
                return f.read()

        self.assertEqual(read("서버.py"), b"new server")
        self.assertIn(b"SECRET", read("설정.json"))
        self.assertEqual(read("client_secrets.json"), b'{"old":1}')
        self.assertEqual(read("youtube_token_history.json"), b'{"refresh_token":"H"}')
        self.assertEqual(read("youtube_token_health.json"), b'{"refresh_token":"HLTH"}')
        self.assertEqual(read("youtube_token_essay.json"), b'{"refresh_token":"ES"}')
        self.assertEqual(read("client_secrets_old.json"), b'{"old":2}')
        self.assertEqual(read(".auto_state.json"), b'{"homeOffset":7}')
        self.assertEqual(read("내목소리/내목소리.wav"), b"RIFF")
        self.assertGreaterEqual(res["files"], 1)

    def test_build_release_skips_all_tokens(self):
        spec = importlib.util.spec_from_file_location("br_2340", os.path.join(ROOT, "build_release.py"))
        br = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(br)
        for name in ("youtube_token_history.json", "youtube_token_health.json",
                     "youtube_token_essay.json", "client_secrets.json",
                     "client_secrets_2.json", "설정.json"):
            self.assertFalse(br.wanted(name, name), name)
        self.assertTrue(br.wanted("engine/version.py", "version.py"))
        self.assertTrue(br.wanted("index.html", "index.html"))


class VersionReadmeTest(unittest.TestCase):
    def test_version_and_readme(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 40))
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.40 자세히", readme)
        self.assertIn("## v2.3.39 자세히", readme)
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v["sha256"]), 64)
        self.assertIn("v" + version_mod.VERSION, v["notes"])


if __name__ == "__main__":
    unittest.main()
