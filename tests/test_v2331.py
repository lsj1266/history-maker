# -*- coding: utf-8 -*-
"""v2.3.31 — 🖼 Pixabay 무료 실사 사진·영상 연동 (0원).

성재님 2026-12-22 — 금고에 저장한 Pixabay API 키로 히스토리메이커가 실사 사진·영상을
자동 검색·다운로드하도록 연결하고 `origin/main` 에 `v2.3.31` 로 배포한다.

핵심 약속을 시험으로 고정한다.
 · 키는 런타임에만 읽는다(설정.json `pixabayKey` 또는 환경변수 `PIXABAY_API_KEY`).
   키 값은 코드·캐시 파일 이름·캐시 내용·로그·저장소 어디에도 남기지 않는다.
 · 이미지 API(photo·horizontal·safesearch·min_width=1280·per_page=10·한국어 lang=ko)와
   영상 API(video_type=film·safesearch·per_page=10·한국어 lang=ko)를 쓴다. AI 생성물은 거른다.
 · 검색 결과는 24시간 로컬 캐시(cache/pixabay/) — 24시간 안에는 API 를 다시 부르지 않는다.
 · Pixabay 다운로드는 User-Agent: Mozilla/5.0 + Referer: https://pixabay.com/ 필수(없으면 403).
 · Pexels 키가 없으면 Pixabay 가 가장 먼저, 둘 다 있으면 Pexels 다음 Pixabay 를 함께/폴백으로.
 · 설정 화면에 Pixabay API 키 입력칸이 있고, 상태 페이로드에 hasPixabayKey 가 있다.

    python -m unittest tests.test_v2331 -v
"""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import health as health_mod          # noqa: E402
from engine import infographic as info_mod       # noqa: E402
from engine import multicut as mc                # noqa: E402
from engine import pixabay as pb                 # noqa: E402
from engine import speech as speech_mod          # noqa: E402
from engine import util                          # noqa: E402
from engine import version as version_mod        # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


def _jpeg_bytes(w=1200, h=800):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 180, 120)).save(buf, "JPEG", quality=85)
    return buf.getvalue()


PHOTO_PAYLOAD = {"totalHits": 500, "hits": [
    {"id": 1282232, "pageURL": "https://pixabay.com/photos/man-power-squat-1282232/",
     "tags": "squat, gym, fitness, exercise, woman, workout",
     "largeImageURL": "https://pixabay.com/get/abc123_1280.jpg",
     "webformatURL": "https://pixabay.com/get/abc123_640.jpg",
     "imageWidth": 4432, "imageHeight": 2955, "user": "Pixer", "isAiGenerated": False},
    {"id": 999, "pageURL": "https://pixabay.com/photos/ai-squat-999/",
     "tags": "squat, gym, fitness, exercise, ai",
     "largeImageURL": "https://pixabay.com/get/ai999_1280.jpg",
     "imageWidth": 4000, "imageHeight": 2600, "user": "AI", "isAiGenerated": True},
]}

KO_PHOTO_PAYLOAD = {"totalHits": 500, "hits": [
    {"id": 555, "pageURL": "https://pixabay.com/ko/photos/%EC%8A%A4%EC%BF%BC%ED%8A%B8-555/",
     "tags": "스쿼트, 운동, 헬스장, 피트니스",
     "largeImageURL": "https://pixabay.com/get/ko555_1280.jpg",
     "imageWidth": 3200, "imageHeight": 2100, "user": "KoreanPix", "isAiGenerated": False},
]}

VIDEO_PAYLOAD = {"totalHits": 500, "hits": [
    {"id": 148204, "pageURL": "https://pixabay.com/videos/id-148204/",
     "tags": "woman, squat, barbell, gym, fitness, exercise",
     "duration": 8, "user": "blackmarketmusic", "isAiGenerated": False,
     "videos": {
         "large": {"url": "https://cdn.pixabay.com/video/2023/01/27/148204-large.mp4",
                   "width": 3840, "height": 2160, "size": 29472595, "thumbnail": "t.jpg"},
         "medium": {"url": "https://cdn.pixabay.com/video/2023/01/27/148204-medium.mp4",
                    "width": 2560, "height": 1440, "size": 13769874, "thumbnail": "t.jpg"},
         "small": {"url": "https://cdn.pixabay.com/video/2023/01/27/148204-793717940_small.mp4",
                   "width": 1920, "height": 1080, "size": 6822201, "thumbnail": "t.jpg"},
         "tiny": {"url": "https://cdn.pixabay.com/video/2023/01/27/148204-793717940_tiny.mp4",
                  "width": 1280, "height": 720, "size": 3438832, "thumbnail": "t.jpg"}}},
    {"id": 2, "pageURL": "https://pixabay.com/videos/id-2/", "tags": "squat gym fitness",
     "duration": 8, "user": "AI", "isAiGenerated": True,
     "videos": {"small": {"url": "https://cdn.pixabay.com/video/ai_small.mp4",
                          "width": 1920, "height": 1080, "size": 1000000}}},
    {"id": 3, "pageURL": "https://pixabay.com/videos/id-3/", "tags": "squat gym fitness",
     "duration": 8, "user": "Low", "isAiGenerated": False,
     "videos": {"tiny": {"url": "https://cdn.pixabay.com/video/low_tiny.mp4",
                         "width": 640, "height": 360, "size": 100000}}},
]}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2331_")
        self._cache = pb.CACHE_DIR
        pb.CACHE_DIR = os.path.join(self.tmp, "cache")
        health_mod._SEARCH_MEMO.clear()
        health_mod._PROVIDER_COOL.clear()
        self._env = mock.patch.dict(os.environ, {"PIXABAY_API_KEY": ""})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        pb.CACHE_DIR = self._cache
        health_mod._SEARCH_MEMO.clear()
        health_mod._PROVIDER_COOL.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)


# ------------------------------------------------------------------ 1. 버전·문서
class VersionTest(unittest.TestCase):
    def test_version_is_2331(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 31))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_mentions_pixabay(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        # v2.3.42 — 새 버전 요약이 앞에 붙어도 최근 버전 설명이 창 안에 들어오게 넓힘 (9000 → 12000)
        # v2.3.53 — 상단 요약 한 줄이 더 붙어 'Ken Burns' 가 12133자로 밀려 12000 → 13000
        # v2.3.56 — 상단 요약 + 자세히 절이 더 붙어 'Ken Burns' 가 13358자로 밀려 13000 → 15000
        # v2.3.58·59 상단 요약이 또 붙어 'Ken Burns' 가 15067자로 밀려 15000 → 16000
        # v2.3.61 상단 요약으로 16447자로 밀려 16000 → 17500
        head = readme[:23000]
        for w in ("Pixabay", "실사", "2.3.31", "pixabayKey", "내 녹음", "Ken Burns", "동영상"):
            self.assertIn(w, head, w)


# ------------------------------------------------------------------ 2. 설정·헤더·화면
class ConfigTest(_Base):
    def test_default_settings_and_key_from(self):
        self.assertIn("pixabayKey", util.DEFAULT_SETTINGS)
        self.assertEqual(util.DEFAULT_SETTINGS["pixabayKey"], "")
        self.assertEqual(pb.key_from({"pixabayKey": "  ABC  "}), "ABC")
        self.assertFalse(pb.has_key({}))
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "ENVKEY"}):
            self.assertEqual(pb.key_from({}), "ENVKEY")
            self.assertEqual(pb.key_from({"pixabayKey": "SETKEY"}), "SETKEY")   # 설정이 먼저

    def test_headers_have_mozilla_ua_and_referer(self):
        h = pb.api_headers()
        self.assertTrue(h["User-Agent"].startswith("Mozilla/5.0"))
        self.assertEqual(h["Referer"], "https://pixabay.com/")
        for u in ("https://pixabay.com/get/x_1280.jpg",
                  "https://cdn.pixabay.com/video/2023/01/27/148204_small.mp4"):
            hd = pb.download_headers(u)
            self.assertTrue(hd["User-Agent"].startswith("Mozilla/5.0"))
            self.assertEqual(hd["Referer"], "https://pixabay.com/")
            self.assertTrue(pb.is_pixabay_url(u))
        self.assertEqual(pb.download_headers("https://upload.wikimedia.org/x.jpg"), {})
        self.assertFalse(pb.is_pixabay_url("https://images.pexels.com/x.jpg"))

    def test_server_and_ui_wiring(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn('for _pk in ("pexelsKey", "pixabayKey", "unsplashKey")', src)
        self.assertIn('"hasPixabayKey"', src)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ('id="pixabayKey"', "body.pixabayKey", "hasPixabayKey",
                  "saveStockKeys", "실사 사진·영상 키 저장"):
            self.assertIn(w, html, w)
        # 상태 페이로드 — 설정.json 의 pixabayKey 를 hasPixabayKey 로 알린다
        srv = _server()
        sp = os.path.join(self.tmp, "설정.json")
        with mock.patch.object(util, "SETTINGS_PATH", sp):
            util.write_json(sp, {"pixabayKey": ""})
            self.assertFalse(srv.state_payload().get("hasPixabayKey"))
            util.write_json(sp, {"pixabayKey": "TESTKEY"})
            self.assertTrue(srv.state_payload().get("hasPixabayKey"))

    def test_api_settings_saves_pixabay_key_not_exposed(self):
        import importlib.util
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        spec = importlib.util.spec_from_file_location("srv_pb2331", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old_path = srv.util.SETTINGS_PATH
        srv.util.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/settings" % port,
                data=json.dumps({"pixabayKey": "PB_SECRET_KEY_123", "validate": False}).encode(),
                method="POST", headers={"Content-Type": "application/json"})
            r = json.loads(urllib.request.urlopen(req, timeout=20).read())
            self.assertTrue((r.get("state") or {}).get("hasPixabayKey"))
            self.assertEqual(srv.util.load_settings().get("pixabayKey"), "PB_SECRET_KEY_123")
            st = json.loads(urllib.request.urlopen(
                "http://127.0.0.1:%d/api/state" % port, timeout=20).read())
            self.assertTrue(st.get("hasPixabayKey"))
            self.assertNotIn("PB_SECRET_KEY_123", json.dumps(st))      # 키 값은 내보내지 않는다
            self.assertNotIn("PB_SECRET_KEY_123", json.dumps(r.get("state") or {}))
        finally:
            httpd.shutdown()
            srv.util.SETTINGS_PATH = old_path


# ------------------------------------------------------------------ 3. 사진 API
class PhotoSearchTest(_Base):
    def test_photo_api_params_and_parse(self):
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append((url, dict(headers or {})))
            return json.dumps(PHOTO_PAYLOAD).encode("utf-8")

        got = pb.search_photos("squat exercise gym", "TESTKEY", limit=10, getter=fake_get)
        self.assertEqual(len(got), 1)                      # AI 생성물(isAiGenerated)은 거른다
        r = got[0]
        self.assertEqual(r["source"], "pixabay")
        self.assertEqual(r["license"], "Pixabay License")
        self.assertEqual(r["url"], "https://pixabay.com/get/abc123_1280.jpg")   # largeImageURL
        self.assertEqual(r["creator"], "Pixer")
        self.assertEqual(r["page"], "https://pixabay.com/photos/man-power-squat-1282232/")
        self.assertEqual((r["width"], r["height"]), (4432, 2955))
        self.assertIn("squat", r["tags"])
        # 요청 주소·헤더
        self.assertTrue(seen[0][0].startswith("https://pixabay.com/api/?"))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0][0]).query)
        self.assertEqual(q["key"], ["TESTKEY"])
        self.assertEqual(q["q"], ["squat exercise gym"])
        self.assertEqual(q["image_type"], ["photo"])
        self.assertEqual(q["orientation"], ["horizontal"])
        self.assertEqual(q["safesearch"], ["true"])
        self.assertEqual(q["min_width"], ["1280"])
        self.assertEqual(q["per_page"], ["10"])
        self.assertNotIn("lang", q)                        # 영문 검색어는 lang 없이
        self.assertTrue(seen[0][1]["User-Agent"].startswith("Mozilla/5.0"))
        self.assertEqual(seen[0][1]["Referer"], "https://pixabay.com/")

    def test_korean_query_uses_lang_ko_and_24h_cache(self):
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append(url)
            return json.dumps(KO_PHOTO_PAYLOAD).encode("utf-8")

        got = pb.search_photos("스쿼트 운동", "TESTKEY", limit=10, getter=fake_get)
        self.assertEqual(len(got), 1)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0]).query)
        self.assertEqual(q["lang"], ["ko"])
        self.assertEqual(q["per_page"], ["10"])
        self.assertIn("스쿼트", got[0]["tags"])
        # 24시간 캐시 — 두 번째 호출은 네트워크를 부르지 않는다
        def boom(*a, **k):
            raise AssertionError("24시간 캐시인데 API 를 다시 불렀습니다")
        got2 = pb.search_photos("스쿼트 운동", "TESTKEY", limit=10, getter=boom)
        self.assertEqual(len(got2), 1)
        self.assertEqual(got2[0]["url"], got[0]["url"])
        # 캐시 파일에 API 키가 없어야 한다(파일 이름·내용 모두)
        files = os.listdir(pb.CACHE_DIR)
        self.assertEqual(len(files), 1)
        self.assertNotIn("TESTKEY", files[0])
        text = open(os.path.join(pb.CACHE_DIR, files[0]), encoding="utf-8").read()
        self.assertNotIn("TESTKEY", text)
        # 24시간이 지나면 다시 API 를 부른다
        path = os.path.join(pb.CACHE_DIR, files[0])
        d = json.load(open(path, encoding="utf-8"))
        d["savedAt"] = time.time() - pb.CACHE_TTL - 60
        json.dump(d, open(path, "w", encoding="utf-8"))
        calls = []
        pb.search_photos("스쿼트 운동", "TESTKEY", limit=10,
                         getter=lambda url, headers=None, timeout=18: (calls.append(url),
                                                                       json.dumps(KO_PHOTO_PAYLOAD).encode())[1])
        self.assertEqual(len(calls), 1)

    def test_no_key_returns_empty_without_network(self):
        def boom(*a, **k):
            raise AssertionError("키가 없는데 네트워크를 불렀습니다")
        self.assertEqual(pb.search_photos("squat gym", "", getter=boom), [])
        self.assertEqual(pb.search_photos_for("squat gym", {}, getter=boom), [])
        self.assertEqual(pb.search_videos("squat gym", "", getter=boom), [])
        self.assertEqual(pb.search_videos_for("squat gym", {}, getter=boom), [])

    def test_error_text_and_log_do_not_leak_key(self):
        try:
            raise urllib.error.HTTPError("https://pixabay.com/api/?key=SECRETKEY1234", 429,
                                         "Too Many Requests", {}, None)
        except Exception as ex:
            txt = pb._error_text(ex)
        self.assertIn("429", txt)
        self.assertNotIn("SECRETKEY1234", txt)
        self.assertNotIn("SECRETKEY1234", pb.sanitize("https://x?key=SECRETKEY1234ABCDEFGHIJKLMNOP"))


# ------------------------------------------------------------------ 4. 영상 API
class VideoSearchTest(_Base):
    def test_video_api_params_and_parse(self):
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append((url, dict(headers or {})))
            return json.dumps(VIDEO_PAYLOAD).encode("utf-8")

        got = pb.search_videos("squat exercise gym", "TESTKEY", limit=10, getter=fake_get)
        self.assertEqual(len(got), 1)                      # AI·저해상도(640×360)는 거른다
        v = got[0]
        self.assertEqual(v["source"], "pixabay")
        self.assertEqual(v["kind"], "video")
        self.assertEqual(v["license"], "Pixabay License")
        self.assertEqual(v["quality"], "small")            # 1920×1080 우선
        self.assertEqual((v["width"], v["height"]), (1920, 1080))
        self.assertTrue(v["url"].endswith("_small.mp4"))
        self.assertEqual(v["duration"], 8.0)
        self.assertEqual(v["creator"], "blackmarketmusic")
        self.assertEqual(len(v["variants"]), 4)
        self.assertTrue(seen[0][0].startswith("https://pixabay.com/api/videos/?"))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0][0]).query)
        self.assertEqual(q["key"], ["TESTKEY"])
        self.assertEqual(q["q"], ["squat exercise gym"])
        self.assertEqual(q["safesearch"], ["true"])
        self.assertEqual(q["per_page"], ["10"])
        self.assertEqual(q["video_type"], ["film"])
        self.assertEqual(seen[0][1]["Referer"], "https://pixabay.com/")

    def test_video_korean_lang_and_cache(self):
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append(url)
            return json.dumps(VIDEO_PAYLOAD).encode("utf-8")

        got = pb.search_videos("스쿼트 운동 영상", "TESTKEY", limit=10, getter=fake_get)
        self.assertEqual(len(got), 1)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0]).query)
        self.assertEqual(q["lang"], ["ko"])
        got2 = pb.search_videos("스쿼트 운동 영상", "TESTKEY", limit=10,
                                getter=lambda *a, **k: (_ for _ in ()).throw(AssertionError("cache miss")))
        self.assertEqual(len(got2), 1)
        self.assertEqual(len(seen), 1)

    def test_video_ok_filters(self):
        good = {"url": "https://cdn.pixabay.com/video/x_small.mp4", "width": 1920, "height": 1080,
                "title": "squat gym", "duration": 8}
        self.assertTrue(pb._video_ok(good))
        self.assertFalse(pb._video_ok(dict(good, width=640, height=360)))
        self.assertFalse(pb._video_ok(dict(good, width=1080, height=1920)))
        self.assertFalse(pb._video_ok(dict(good, url="https://cdn.pixabay.com/video/x.jpg")))
        self.assertFalse(pb._video_ok(dict(good, title="bikini squat")))
        self.assertFalse(pb._video_ok(dict(good, duration=400)))

    def test_health_search_videos_helper(self):
        def fake_get(url, headers=None, timeout=18):
            self.assertIn("/api/videos/", url)
            return json.dumps(VIDEO_PAYLOAD).encode("utf-8")
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            got = health_mod.search_videos("squat exercise gym", {"pixabayKey": "TESTKEY"}, limit=10)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["kind"], "video")
        # 키가 없으면 빈 목록(네트워크 없음)
        with mock.patch.object(health_mod, "_http_get",
                               side_effect=AssertionError("no key but network")):
            self.assertEqual(health_mod.search_videos("squat gym", {}, limit=10), [])


# ------------------------------------------------------------------ 5. 다운로드 (UA + Referer)
class DownloadTest(_Base):
    def test_download_photo_sends_pixabay_headers(self):
        calls = []

        def fake_get(url, headers=None, timeout=18):
            calls.append((url, dict(headers or {})))
            return _jpeg_bytes(1200, 800)

        dest = os.path.join(self.tmp, "p.jpg")
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            health_mod.download_photo("https://pixabay.com/get/abc123_1280.jpg", dest)
        self.assertTrue(os.path.isfile(dest))
        self.assertTrue(calls[0][1]["User-Agent"].startswith("Mozilla/5.0"))
        self.assertEqual(calls[0][1]["Referer"], "https://pixabay.com/")
        from PIL import Image
        self.assertEqual(Image.open(dest).size, (1200, 800))

    def test_download_photo_non_pixabay_has_no_referer(self):
        calls = []

        def fake_get(url, headers=None, timeout=18):
            calls.append(dict(headers or {}))
            return _jpeg_bytes(1200, 800)

        dest = os.path.join(self.tmp, "w.jpg")
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            health_mod.download_photo("https://upload.wikimedia.org/w/x.jpg", dest)
        self.assertNotIn("Referer", calls[0])
        self.assertTrue(os.path.isfile(dest))

    def test_pixabay_download_photo(self):
        calls = []

        def fake_get(url, headers=None, timeout=18):
            calls.append(dict(headers or {}))
            return _jpeg_bytes(1000, 700)

        dest = os.path.join(self.tmp, "p2.jpg")
        pb.download_photo("https://pixabay.com/get/ko555_1280.jpg", dest, getter=fake_get)
        self.assertTrue(os.path.isfile(dest))
        self.assertEqual(calls[0]["Referer"], "https://pixabay.com/")
        self.assertTrue(calls[0]["User-Agent"].startswith("Mozilla/5.0"))

    def test_download_video_sends_headers_and_saves(self):
        calls = []

        def fake_get(url, headers=None, timeout=18):
            calls.append(dict(headers or {}))
            return b"\x00\x00\x00\x1cftypmp42" + b"\x00" * 30000

        dest = os.path.join(self.tmp, "v.mp4")
        pb.download_video("https://cdn.pixabay.com/video/2023/01/27/148204_small.mp4", dest,
                          getter=fake_get)
        self.assertTrue(os.path.isfile(dest))
        self.assertGreater(os.path.getsize(dest), 30000)
        self.assertTrue(calls[0]["User-Agent"].startswith("Mozilla/5.0"))
        self.assertEqual(calls[0]["Referer"], "https://pixabay.com/")
        # 너무 작은 응답은 실패
        with self.assertRaises(RuntimeError):
            pb.download_video("https://cdn.pixabay.com/video/x_small.mp4",
                              os.path.join(self.tmp, "bad.mp4"),
                              getter=lambda url, headers=None, timeout=18: b"123")


# ------------------------------------------------------------------ 6. 우선순위·폴백
class ProviderOrderTest(_Base):
    def _pexels_payload(self):
        return {"photos": [{"src": {"large2x": "https://images.pexels.com/photos/1/squat.jpg"},
                            "alt": "squat workout gym", "photographer": "Pex",
                            "url": "https://pexels.com/p/1", "width": 2400, "height": 1600}]}

    def test_pexels_absent_uses_pixabay_first(self):
        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "ENVKEY"}):
            seen = []

            def fake_get(url, headers=None, timeout=18):
                seen.append(url)
                if url.startswith("https://pixabay.com/api/?"):
                    return json.dumps(PHOTO_PAYLOAD).encode()
                raise AssertionError("Pixabay 가 먼저 성공했는데 다른 곳을 불렀습니다: " + url)

            health_mod._SEARCH_MEMO.clear()
            with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
                got = health_mod.search_photos("squat exercise gym", {}, limit=10)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["source"], "pixabay")
        self.assertTrue(seen[0].startswith("https://pixabay.com/api/?"))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(seen[0]).query)
        self.assertEqual(q["key"], ["ENVKEY"])

    def test_both_keys_pexels_first_then_pixabay_merge(self):
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append((url, dict(headers or {})))
            if "api.pexels.com" in url:
                return json.dumps(self._pexels_payload()).encode()
            if url.startswith("https://pixabay.com/api/?"):
                return json.dumps(PHOTO_PAYLOAD).encode()
            raise AssertionError("예상 밖 호출: " + url)

        health_mod._SEARCH_MEMO.clear()
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            got = health_mod.search_photos("squat exercise gym",
                                           {"pexelsKey": "PK", "pixabayKey": "PBKEY"}, limit=5)
        self.assertEqual([r["source"] for r in got], ["pexels", "pixabay"])
        self.assertEqual(seen[0][1].get("Authorization"), "PK")
        self.assertIn("api.pexels.com", seen[0][0])
        self.assertTrue(seen[1][0].startswith("https://pixabay.com/api/?"))

    def test_pexels_empty_falls_back_to_pixabay(self):
        def fake_get(url, headers=None, timeout=18):
            if "api.pexels.com" in url:
                return json.dumps({"photos": []}).encode()
            if url.startswith("https://pixabay.com/api/?"):
                return json.dumps(PHOTO_PAYLOAD).encode()
            raise AssertionError("예상 밖 호출: " + url)

        health_mod._SEARCH_MEMO.clear()
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            got = health_mod.search_photos("squat exercise gym",
                                           {"pexelsKey": "PK", "pixabayKey": "PBKEY"}, limit=5)
        self.assertEqual([r["source"] for r in got], ["pixabay"])

    def test_pixabay_429_falls_back_to_openverse(self):
        def fake_get(url, headers=None, timeout=18):
            if url.startswith("https://pixabay.com/api/?"):
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            if "api.openverse.org" in url:
                return json.dumps({"results": [{
                    "url": "https://upload.wikimedia.org/a/squat1.jpg", "title": "Squat exercise",
                    "creator": "Kim", "license": "by", "license_version": "4.0", "source": "flickr",
                    "foreign_landing_url": "https://x/1", "width": 2400, "height": 1600,
                    "tags": [{"name": "squat"}]}]}).encode()
            raise AssertionError("예상 밖 호출: " + url)

        with mock.patch.dict(os.environ, {"PIXABAY_API_KEY": "ENVKEY"}):
            health_mod._SEARCH_MEMO.clear()
            with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
                got = health_mod.search_photos("squat exercise gym", {}, limit=5)
        self.assertTrue(got)
        self.assertNotEqual(got[0].get("source"), "pixabay")
        self.assertIn("pixabay", health_mod._PROVIDER_COOL)

    def test_credits_show_pixabay(self):
        line = health_mod.photo_credit_line({"photo": "x.jpg", "photo_source": "pixabay",
                                             "photo_title": "squat gym", "photo_creator": "Pixer",
                                             "photo_license": "Pixabay License"})
        self.assertIn("Pixabay", line)
        line2 = info_mod.photo_credit({"source": "pixabay", "title": "squat gym",
                                       "creator": "Pixer", "license": "Pixabay License"})
        self.assertIn("Pixabay", line2)


def _make_wav(path, pieces, sr=24000, amp=0.33):
    """시험용 모노 WAV — pieces: [("sil", 초), ("tone", 초), ...]."""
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


def _solid_jpeg(path, rgb, w=640, h=360):
    from PIL import Image
    Image.new("RGB", (w, h), rgb).save(path, "JPEG", quality=85)
    return path


# ------------------------------------------------------------------ 7. 🎙 내 녹음 음성 모드
class MyVoiceTest(_Base):
    def test_filter_chain_is_light_clean_eq(self):
        self.assertIn("voiceFile", util.DEFAULT_SETTINGS)
        af = speech_mod.MYVOICE_AF
        for w in ("highpass=f=110", "lowpass=f=6800", "equalizer=f=120:t=q:w=3:g=-10",
                  "equalizer=f=250:t=q:w=2:g=-7", "equalizer=f=420:t=q:w=2:g=-5",
                  "afftdn=nr=10:nf=-40:tn=0", "deesser=i=0.4",
                  "equalizer=f=2800:t=q:w=1.5:g=2",
                  "loudnorm=I=-16:TP=-1.5:LRA=8"):
            self.assertIn(w, af, w)
        self.assertNotIn("anlmdn", af)             # some ffmpeg builds SIGABRT
        self.assertNotIn("agate", af)              # 금속성 울림 방지 — 가볍게
        self.assertNotIn("nr=26", af)

    def test_align_sentences_uses_silence_segment_boundaries(self):
        segs = [(0.5, 1.7), (2.25, 3.25), (3.8, 4.7)]
        sents = ["첫 문장입니다.", "두 번째 문장입니다.", "세 번째 문장입니다."]
        got = speech_mod.align_sentences(sents, segs)
        self.assertEqual(len(got), 3)
        self.assertAlmostEqual(got[0]["start"], 0.5, places=2)
        self.assertAlmostEqual(got[0]["end"], 1.7, places=2)
        self.assertAlmostEqual(got[1]["start"], 2.25, places=2)
        self.assertAlmostEqual(got[1]["end"], 3.25, places=2)
        self.assertAlmostEqual(got[2]["start"], 3.8, places=2)
        self.assertAlmostEqual(got[2]["end"], 4.7, places=2)
        # 문장이 구간보다 많으면 말소리 시간축을 비례로 나눈다(사이는 무음 그대로)
        got2 = speech_mod.align_sentences(["가나다라마바사아", "자차카타파하"], [(1.0, 2.0), (2.6, 3.6)])
        self.assertAlmostEqual(got2[0]["start"], 1.0, places=2)
        self.assertAlmostEqual(got2[-1]["end"], 3.6, places=2)

    def test_build_my_voice_narration_real_ffmpeg(self):
        wav = _make_wav(os.path.join(self.tmp, "my.wav"), [
            ("sil", 0.5), ("tone", 1.2), ("sil", 0.55), ("tone", 1.0),
            ("sil", 0.55), ("tone", 0.9), ("sil", 0.5)])
        scenes = [{"heading": "도입", "text": "첫 문장입니다."},
                  {"heading": "정리", "text": "두 번째 문장입니다. 세 번째 문장입니다."}]
        logs = []
        res = speech_mod.build_my_voice_narration(
            scenes, self.tmp, wav, {"gap": 0.8}, log=logs.append)
        self.assertEqual(res["engine"], "myvoice")
        self.assertEqual(len(res["scenes"]), 2)
        self.assertEqual(res["speechSegments"], 3)          # 무음 3곳 → 말소리 구간 3개
        self.assertEqual(sum(len(s["sentences"]) for s in res["scenes"]), 3)
        # 무음 구간 기준 — 첫 문장은 첫 톤 구간(1.2초)에 맞춰지고, 둘째 장면은 둘째·셋째 톤과 그 사이 무음을 품는다
        self.assertAlmostEqual(res["scenes"][0]["duration"], 1.2, delta=0.25)
        self.assertAlmostEqual(res["scenes"][1]["duration"], 2.45, delta=0.3)
        self.assertAlmostEqual(res["scenes"][1]["sentences"][1]["start"], 1.55, delta=0.2)
        self.assertAlmostEqual(res["scenes"][1]["sentences"][1]["end"], 2.45, delta=0.3)
        self.assertAlmostEqual(res["duration"],
                               sum(s["duration"] for s in res["scenes"]) + 0.8, places=2)
        self.assertTrue(os.path.isfile(res["wav"]))
        self.assertGreater(os.path.getsize(res["wav"]), 50000)
        # 문장 시각은 장면 길이 안에 있어야 한다
        for sc in res["scenes"]:
            for st in sc["sentences"]:
                self.assertGreaterEqual(st["start"], 0.0)
                self.assertLessEqual(st["end"], sc["duration"] + 0.01)
                self.assertLess(st["start"], st["end"])

    def test_prepare_my_voice_selection_and_fallback(self):
        wav = _make_wav(os.path.join(self.tmp, "ok.wav"), [("sil", 0.3), ("tone", 1.0), ("sil", 0.4)])
        scenes = [{"heading": "a", "text": "첫 문장입니다."}]
        # ① 고른 파일이 없으면 None → 기존 AI 성우 경로
        self.assertEqual(speech_mod.my_voice_file({"voiceFile": os.path.join(self.tmp, "nope.wav")}), "")
        self.assertIsNone(speech_mod.prepare_my_voice(scenes, self.tmp, {"voiceFile": ""}, {}))
        # ② 파일이 망가졌으면 로그를 남기고 None(조용한 폴백)
        bad = os.path.join(self.tmp, "bad.wav")
        with open(bad, "wb") as f:
            f.write(b"not a wav" * 500)
        logs = []
        out = speech_mod.prepare_my_voice(scenes, self.tmp, {"voiceFile": bad}, {}, log=logs.append)
        self.assertIsNone(out)
        self.assertTrue(any("AI 성우로 진행" in x for x in logs))
        # ③ 정상 파일이면 내 목소리로
        out2 = speech_mod.prepare_my_voice(scenes, self.tmp, {"voiceFile": wav}, {"gap": 0.8},
                                           log=lambda *_: None)
        self.assertEqual(out2["engine"], "myvoice")
        self.assertEqual(out2["voiceFile"], "ok.wav")

    def test_build_narration_uses_my_voice_before_tts_and_falls_back(self):
        wav = _make_wav(os.path.join(self.tmp, "ok.wav"), [("sil", 0.3), ("tone", 1.0), ("sil", 0.4)])
        scenes = [{"heading": "a", "text": "첫 문장입니다."}]
        # 내 목소리 성공 시 AI TTS 엔진 선택(resolve_engine)까지 가지 않는다
        with mock.patch.object(speech_mod, "resolve_engine",
                               side_effect=AssertionError("TTS path called")):
            res = speech_mod.build_narration(scenes, self.tmp, {"voiceFile": wav, "gap": 0.8},
                                             log=lambda *_: None)
        self.assertEqual(res["engine"], "myvoice")
        # 망가진 파일 → AI 성우 경로로 넘어간다(resolve_engine 호출)
        bad = os.path.join(self.tmp, "bad.wav")
        with open(bad, "wb") as f:
            f.write(b"not a wav" * 500)
        class _Marker(Exception):
            pass
        with mock.patch.object(speech_mod, "resolve_engine", side_effect=_Marker("tts")):
            with self.assertRaises(_Marker):
                speech_mod.build_narration(scenes, self.tmp, {"voiceFile": bad}, log=lambda *_: None)

    def test_api_voice_file_upload_and_clear(self):
        import importlib.util
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        spec = importlib.util.spec_from_file_location("srv_myvoice2331", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old_path, old_base = srv.util.SETTINGS_PATH, srv.util.BASE
        srv.util.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        srv.util.BASE = self.tmp
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            wav = _make_wav(os.path.join(self.tmp, "v.wav"), [("sil", 0.2), ("tone", 0.8)])
            import base64
            b64 = base64.b64encode(open(wav, "rb").read()).decode()
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/voice-file" % port,
                data=json.dumps({"name": "내 녹음.wav", "data": "data:audio/wav;base64," + b64}).encode(),
                method="POST", headers={"Content-Type": "application/json"})
            r = json.loads(urllib.request.urlopen(req, timeout=20).read())
            self.assertTrue(r.get("ok"))
            self.assertTrue(r.get("hasVoiceFile"))
            saved = srv.util.load_settings().get("voiceFile")
            self.assertTrue(os.path.isfile(saved))
            self.assertIn("내목소리", saved)
            st = json.loads(urllib.request.urlopen(
                "http://127.0.0.1:%d/api/state" % port, timeout=20).read())
            self.assertTrue(st.get("hasVoiceFile"))
            self.assertIn("wav", st.get("voiceFileName"))
            # 확장자 검사
            req2 = urllib.request.Request(
                "http://127.0.0.1:%d/api/voice-file" % port,
                data=json.dumps({"name": "note.txt", "data": b64}).encode(),
                method="POST", headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req2, timeout=20)
            self.assertEqual(cm.exception.code, 400)
            # 지우기 → AI 성우로 회귀
            req3 = urllib.request.Request(
                "http://127.0.0.1:%d/api/voice-file" % port,
                data=json.dumps({"clear": True}).encode(),
                method="POST", headers={"Content-Type": "application/json"})
            r3 = json.loads(urllib.request.urlopen(req3, timeout=20).read())
            self.assertFalse(r3.get("hasVoiceFile"))
            self.assertEqual(srv.util.load_settings().get("voiceFile"), "")
        finally:
            httpd.shutdown()
            srv.util.SETTINGS_PATH = old_path
            srv.util.BASE = old_base

    def test_ui_and_private_folder_never_uploaded(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("내 녹음 음성 파일 선택", "voiceFileInput", "uploadVoiceFile", "clearVoiceFile",
                  "/api/voice-file", "hasVoiceFile"):
            self.assertIn(w, html, w)
        gi = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
        self.assertIn("내목소리/", gi)
        br = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
        self.assertIn('"내목소리"', br)


# ------------------------------------------------------------------ 8. 품질 (켄번즈·영상·자막·밝은 톤)
class QualityTest(_Base):
    def test_cut_length_is_3_to_5_seconds(self):
        self.assertLessEqual(mc.MAX_SEG, 5.3)
        self.assertGreaterEqual(mc.MAX_SEG, 4.5)
        self.assertGreaterEqual(mc.MIN_SEG, 3.0)
        self.assertAlmostEqual(mc.XFADE, 0.8, places=2)

    def test_health_overlay_only_is_transparent_and_has_content(self):
        from PIL import Image
        board = health_mod.fallback_board("스쿼트 10주", "squat", 4)
        sl = [s for s in board["slides"] if s.get("type") in health_mod.PHOTO_TYPES][0]
        sl = dict(sl, photo=_solid_jpeg(os.path.join(self.tmp, "p.jpg"), (150, 170, 190), 1280, 720))
        im = health_mod.draw_slide(sl, idx=0, total=4, overlay_only=True)
        self.assertEqual(im.mode, "RGBA")
        self.assertEqual(im.size, (1920, 1080))
        self.assertEqual(im.getpixel((2, 2))[3], 0)          # 배경은 투명
        a = im.getchannel("A")
        self.assertGreater(a.getextrema()[1], 100)           # 글자·뱃지·워터마크는 불투명

    def test_infographic_photo_overlay_png(self):
        from PIL import Image
        out = os.path.join(self.tmp, "ov.png")
        info_mod.render_photo_overlay(out, scene={}, text="찬 공기는 무겁습니다",
                                      point_label="핵심 원리", heading="성에", number="3배")
        with Image.open(out) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((1, 1))[3], 0)
            self.assertGreater(im.getchannel("A").getextrema()[1], 100)

    def test_brightness_preference(self):
        dark = _solid_jpeg(os.path.join(self.tmp, "dark.jpg"), (12, 14, 16))
        bright = _solid_jpeg(os.path.join(self.tmp, "bright.jpg"), (235, 230, 220))
        ld, lb = pb.image_luma(dark), pb.image_luma(bright)
        self.assertLess(ld, pb.BRIGHT_MIN)
        self.assertGreater(lb, pb.BRIGHT_GOOD)
        # _pick_photo — 같은 조건이면 밝은 사진을 먼저 고른다
        rem = [{"path": dark, "query": "squat gym", "brightness": ld},
               {"path": bright, "query": "squat gym", "brightness": lb}]
        picked = info_mod._pick_photo(rem, "squat 자세")
        self.assertEqual(picked["path"], bright)

    def test_pick_video_prefers_bright_and_skips_dark(self):
        cands = [{"url": "https://cdn.pixabay.com/video/a_small.mp4", "title": "squat gym",
                  "creator": "A", "width": 1920, "height": 1080, "duration": 8},
                 {"url": "https://cdn.pixabay.com/video/b_small.mp4", "title": "squat gym",
                  "creator": "B", "width": 1920, "height": 1080, "duration": 8}]
        lumas = {"1": 40.0, "2": 95.0}

        def fake_dl(url, dest):
            with open(dest, "wb") as f:
                f.write(b"\x00\x00\x00\x1cftypmp42" + b"0" * 30000)
            return dest

        rec = pb.pick_video(["squat gym"], {"pixabayKey": "PBKEY"}, os.path.join(self.tmp, "vids"), "t1",
                            searcher=lambda q, s, limit=4: cands, downloader=fake_dl,
                            luma_fn=lambda p: lumas.get(p.rsplit("_", 1)[-1].split(".")[0], 90.0))
        self.assertIsNotNone(rec)
        self.assertGreaterEqual(rec["brightness"], pb.BRIGHT_GOOD)   # 밝은 두 번째 영상 선택
        self.assertEqual(rec["creator"], "B")
        self.assertIn("Pixabay", rec["credit"])
        # 너무 어두운 영상은 쓰지 않는다
        rec2 = pb.pick_video(["squat gym"], {"pixabayKey": "PBKEY"}, os.path.join(self.tmp, "vids"), "t2",
                             searcher=lambda q, s, limit=4: cands[:1], downloader=fake_dl,
                             luma_fn=lambda p: 8.0, max_tries=1)
        self.assertIsNone(rec2)
        # 키가 없으면 검색하지 않는다
        with mock.patch.object(pb, "search_videos_for", side_effect=AssertionError("no key")):
            self.assertIsNone(pb.pick_video(["x"], {}, os.path.join(self.tmp, "vids"), "t3"))

    def test_health_expand_cuts_mixes_video_clips(self):
        n = 4
        board = health_mod.fallback_board("스쿼트 10주", "squat", n)
        scenes, narr, sp = [], [], []
        for i in range(n):
            txt = "스쿼트 자세를 맞춥니다. 무릎은 발끝 방향으로 갑니다. 10초씩 6세트를 합니다."
            scenes.append({"text": txt, "heading": "장면 %d" % (i + 1)})
            sens, t = [], 0.0
            for snt in txt.split(". "):
                sens.append({"text": snt, "start": round(t, 3), "end": round(t + 4.4, 3)})
                t += 4.6
            d = round(t - 0.2, 3)
            narr.append({"text": txt, "duration": d, "sentences": sens})
            sp.append({"image": "", "duration": round(d + 1.6, 3), "cues": []})
        stills = health_mod.build_stills(board, n, self.tmp, log=lambda *_: None, photos=False)
        for i, scp in enumerate(sp):
            scp["image"] = stills[i]["path"]
        calls = {"n": 0}

        def fake_search(q, s, limit=12, page=1):
            calls["n"] += 1
            return [{"url": "https://upload.wikimedia.org/x/%d.jpg" % calls["n"],
                     "title": "squat exercise", "creator": "Kim", "license": "CC BY 4.0",
                     "source": "wikimedia", "page": "https://x", "width": 2400, "height": 1600}]

        fake_mp4 = os.path.join(self.tmp, "clip.mp4")
        with open(fake_mp4, "wb") as f:
            f.write(b"\x00\x00\x00\x1cftypmp42" + b"0" * 30000)

        def fake_pick(queries, settings, dest_dir, tag, **kw):
            return {"path": fake_mp4, "url": "https://cdn.pixabay.com/video/x_small.mp4",
                    "title": "squat gym", "creator": "Pixer", "license": "Pixabay License",
                    "source": "pixabay", "credit": "squat gym · Pixer · Pixabay License · Pixabay"}

        with mock.patch.object(health_mod, "download_photo",
                               side_effect=lambda u, dest, timeout=25: _solid_jpeg(dest, (180, 200, 220), 960, 540)), \
                mock.patch.object(pb, "pick_video", side_effect=fake_pick):
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.tmp, gap=0.8,
                settings={"pixabayKey": "PBKEY"}, log=lambda *_: None, searcher=fake_search)
        vids = [p for p in plan if p.get("video")]
        self.assertGreaterEqual(len(vids), 1)
        self.assertEqual(info["videos"], len(vids))
        self.assertIn("실사 동영상", health_mod.cut_summary(info))
        vp = vids[0]
        self.assertEqual(vp["video"], fake_mp4)
        ov = [c for c in (vp.get("cues") or []) if str(c.get("png") or "").find("ov_") >= 0]
        self.assertTrue(ov)
        self.assertTrue(os.path.isfile(ov[0]["png"]))
        self.assertGreaterEqual(ov[0]["end"], 1.0)
        self.assertTrue(any("동영상:" in c for c in info["credits"]))

    def test_infographic_expand_cuts_mixes_video_clips(self):
        from PIL import Image
        n = 4
        scenes, narr, sp = [], [], []
        for i in range(n):
            txt = "찬 공기는 무겁습니다. 바닥에 머뭅니다. 문틈으로 샙니다."
            scenes.append({"heading": "장면 %d" % (i + 1), "text": txt, "keyword_ko": "성에", "chapter": "원리"})
            sens, t = [], 0.0
            for snt in txt.split(". "):
                sens.append({"text": snt, "start": round(t, 3), "end": round(t + 4.4, 3)})
                t += 4.6
            d = round(t - 0.2, 3)
            narr.append({"text": txt, "duration": d, "sentences": sens})
            sp.append({"image": "", "duration": round(d + 1.6, 3), "cues": []})
        pool = []
        for i in range(n):
            row = []
            for k in range(3):
                p = _solid_jpeg(os.path.join(self.tmp, "s_%d_%d.jpg" % (i, k)), (170, 190, 210), 960, 540)
                row.append({"path": p, "query": "frost window glass", "title": "frost",
                            "creator": "Pix", "license": "Pixabay License", "source": "pixabay",
                            "page": "https://x", "credit": "frost · Pix · Pixabay License · Pixabay",
                            "brightness": 120.0})
            pool.append(row)
        fake_mp4 = os.path.join(self.tmp, "clip2.mp4")
        with open(fake_mp4, "wb") as f:
            f.write(b"\x00\x00\x00\x1cftypmp42" + b"0" * 30000)

        def fake_pick(queries, settings, dest_dir, tag, **kw):
            return {"path": fake_mp4, "url": "https://cdn.pixabay.com/video/y_small.mp4",
                    "title": "frost", "creator": "Pixer", "credit": "frost · Pixer · Pixabay License · Pixabay"}

        with mock.patch.object(pb, "pick_video", side_effect=fake_pick):
            cuts, plan, info = info_mod.expand_cuts(
                scenes, narr, sp, pool, self.tmp, gap=0.8,
                settings={"pixabayKey": "PBKEY"}, log=lambda *_: None,
                preset="science", watermark="역사창고")
        vids = [p for p in plan if p.get("video")]
        self.assertGreaterEqual(len(vids), 1)
        self.assertEqual(info["videos"], len(vids))
        self.assertIn("실사 동영상", info_mod.cut_summary(info))
        vp = vids[0]
        self.assertEqual(vp["video"], fake_mp4)
        ov = [c for c in (vp.get("cues") or []) if str(c.get("png") or "").find("ov_") >= 0]
        self.assertTrue(ov)
        with Image.open(ov[0]["png"]) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((1, 1))[3], 0)
        # 설정이 없으면(키 없음) 동영상 컷 0 — 기존 사진 흐름 그대로
        cuts2, plan2, info2 = info_mod.expand_cuts(
            scenes, narr, sp, pool, self.tmp, gap=0.8, log=lambda *_: None, preset="science")
        self.assertEqual(info2["videos"], 0)
        self.assertFalse(any(p.get("video") for p in plan2))

    def test_server_kenburns_and_video_filter(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("motion=(not stick)", src)              # 건강창고 실사 컷에도 켄번즈
        self.assertNotIn("motion=(not stick and not health_on)", src)
        vsrc = open(os.path.join(ROOT, "engine", "video.py"), encoding="utf-8").read()
        self.assertIn("force_original_aspect_ratio=increase", vsrc)
        self.assertIn("crop=%d:%d,setsar=1,fps=%d", vsrc)      # 16:9 크롭 · 25fps


if __name__ == "__main__":
    unittest.main(verbosity=2)
