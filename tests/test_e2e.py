# -*- coding: utf-8 -*-
"""E2E 테스트 — 가짜 Gemini + 모의 미디어(그림/오프닝 영상/ElevenLabs)로 전체 파이프라인 실행.

실제 위키백과/커먼즈/edge-tts/ffmpeg를 쓰고,
Gemini 텍스트·Nano Banana 그림·Omni Flash 영상·ElevenLabs 성우만 대체한다.
    python -m unittest tests.test_e2e -v
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import eleven as eleven_mod, media as media_mod, script as script_mod, util  # noqa: E402
from engine import auto as auto_mod, youtube_upload as yt_mod  # noqa: E402
from engine import version as version_mod  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("srv", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)

N_SCENES = 6
FAKE_OUTLINE = {
    "title": "천 년 전 하늘을 읽은 사람들",
    "hook": "별을 보는 탑이 왜 경주 한복판에 서 있을까요?",
    "scenes": [
        {"heading": "별을 읽는 탑", "keyword_ko": "첨성대", "keyword_en": "Cheomseongdae",
         "shot": "wide establishing", "imagePromptEn": "ancient stone observatory at dusk"},
        {"heading": "돌 362개", "keyword_ko": "첨성대 돌", "keyword_en": "Cheomseongdae stone",
         "shot": "close-up", "imagePromptEn": "weathered stone blocks in golden light"},
        {"heading": "하늘의 기록", "keyword_ko": "신라 천문", "keyword_en": "Silla astronomy",
         "shot": "medium shot", "imagePromptEn": "astronomers charting stars by lamplight"},
        {"heading": "왕의 권위", "keyword_ko": "신라 왕관", "keyword_en": "Silla crown",
         "shot": "medium shot", "imagePromptEn": "gold crown on a stone altar"},
        {"heading": "경주의 밤", "keyword_ko": "경주 유적", "keyword_en": "Gyeongju heritage",
         "shot": "wide shot", "imagePromptEn": "night sky over ancient tombs"},
        {"heading": "남은 질문", "keyword_ko": "경주 첨성대", "keyword_en": "Cheomseongdae night",
         "shot": "low angle", "imagePromptEn": "observatory silhouette under stars"},
    ],
}
FAKE_TEXT = ("선덕여왕의 시대, 경주의 한복판에 9미터의 돌탑이 세워졌습니다. "
             "사람들은 이 탑이 하늘의 움직임을 읽는 장치라고 말합니다. "
             "그런데 진짜 반전은 여기서 시작됩니다. 돌 하나하나에 숨은 숫자가 있었습니다. "
             "362개의 돌은 한 해의 날짜와 거의 맞아떨어집니다. "
             "이것이 우연일까요, 아니면 계산된 설계일까요. "
             # v2.3.11 — 4분·6장면이면 장면당 220자 안팎이어야 분량 점검을 통과한다
             "탑의 그림자와 별자리는 계절마다 조금씩 다르게 움직였고, 그 차이는 기록으로 남았습니다.")

class FakeGemini:
    calls = []

    def __init__(self, keys, log=print):
        self.keys = keys

    def discover_models(self):
        return ["gemini-fake-flash"]

    def generate(self, prompt, max_tokens=3000, temperature=0.9, json_mode=False, tries=8):
        FakeGemini.calls.append(prompt[:60])
        if "업로드 세트" in prompt:
            return json.dumps({
                "titles": ["천 년 전 하늘을 읽은 사람들", "별을 읽은 돌탑의 비밀", "경주 첨성대, 숨은 숫자"],
                "thumbnail_lines": ["별을 읽은 탑", "숨은 숫자 362"],
                "description": "경주 한복판, 9미터 돌탑에 숨은 숫자가 있습니다.",
                "hashtags": ["#역사", "#신라", "#미스터리"],
                "tags": ["첨성대", "신라 천문", "선덕여왕", "경주 여행", "역사 다큐"],
                "playlist": "경주 역사 미스터리",
                "pinned_comment": "여러분은 이 탑이 무엇을 관측했다고 생각하시나요?",
            }, ensure_ascii=False)
        if "역사 미스터리" in prompt and "topics" in prompt:
            return json.dumps({"topics": [{"title": "테스트 주제 A", "hook": "왜?"}]}, ensure_ascii=False)
        if "설계도" in prompt or '"scenes"' in prompt:
            return json.dumps(FAKE_OUTLINE, ensure_ascii=False)
        parts = []
        for s in FAKE_OUTLINE["scenes"]:
            parts.append("[장면: %s | %s]\n%s" % (s["keyword_ko"], s["keyword_en"], FAKE_TEXT))
        return "\n\n".join(parts)


# ------------------------------------------------------------------ 모의 미디어
MEDIA_CALLS = {"image": [], "video": [], "eleven": 0}


def fake_image(prompt, out_path, key, model="gemini-nano-banana-3", aspect="16:9", size="2K",
               timeout=240, log=None):
    from PIL import Image, ImageDraw
    import hashlib
    MEDIA_CALLS["image"].append({"prompt": prompt, "aspect": aspect, "model": model})
    w, h = (1440, 2560) if aspect == "9:16" else (2560, 1440)
    # v2.3.15 — 장면 프롬프트마다 다른 그림(중복 해시 가드에 걸리지 않게)
    hi = hashlib.sha1(str(prompt or "").encode("utf-8")).hexdigest()
    im = Image.new("RGB", (w, h), (40 + int(hi[:2], 16) % 90, 36 + int(hi[2:4], 16) % 80,
                                        26 + int(hi[4:6], 16) % 90))
    d = ImageDraw.Draw(im)
    for k in range(6):
        x0 = (int(hi[k * 2:k * 2 + 2], 16) * 7) % (w - 200)
        y0 = (int(hi[k * 2 + 1:k * 2 + 3] or "0f", 16) * 5) % (h - 200)
        d.ellipse([x0, y0, x0 + 220, y0 + 220],
                  fill=(40 + (int(hi[k:k + 2], 16) * 3) % 200,
                        40 + (int(hi[k + 2:k + 4], 16) * 5) % 200,
                        40 + (int(hi[k + 4:k + 6], 16) * 7) % 200))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    im.save(out_path, "JPEG", quality=88)
    return out_path


def fake_video(prompt, out_path, key, model="gemini-omni-1.2-flash", image_path=None,
               seconds=7, resolution="1080p", aspect="16:9", timeout=900, log=None):
    ffmpeg, _ = util.find_ffmpeg()
    MEDIA_CALLS["video"].append({"prompt": prompt, "seconds": seconds, "image": image_path})
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                    "-i", "color=c=0x2a2118:s=1920x1080:r=25", "-t", str(seconds),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", out_path],
                   check=True)
    return out_path


def fake_eleven(text, path, key, voice_id, model="eleven_multilingual_v2", timeout=240,
                stability=0.65, similarity_boost=0.75, style=0.25, tries=3):
    ffmpeg, _ = util.find_ffmpeg()
    MEDIA_CALLS["eleven"] += 1
    dur = max(0.6, len(text) / 9.0)
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=180:duration=%.2f" % dur,
                    "-c:a", "libmp3lame", "-b:a", "64k", path], check=True)
    return True


class BaseE2E(unittest.TestCase):
    job = None

    @classmethod
    def _run(cls, job):
        t = threading.Thread(target=srv.run_pipeline, args=(job,), daemon=True)
        t.start()
        deadline = time.time() + 900
        while job.status == "running" and time.time() < deadline:
            time.sleep(2)
        return job


class DocE2ETest(BaseE2E):
    @classmethod
    def setUpClass(cls):
        FakeGemini.calls = []
        MEDIA_CALLS["image"].clear()
        MEDIA_CALLS["video"].clear()
        base = os.path.join(ROOT, "_e2e_tmp")
        os.makedirs(base, exist_ok=True)
        cls.tmp = tempfile.mkdtemp(prefix="hs_doc_", dir=base)
        cls.old_out = util.OUTPUT_ROOT
        cls.old_base = util.BASE
        util.BASE = cls.tmp
        util.OUTPUT_ROOT = cls.tmp
        cls.old_settings_path = util.SETTINGS_PATH
        util.SETTINGS_PATH = os.path.join(cls.tmp, "설정.json")
        cls.old_gemini = script_mod.Gemini
        script_mod.Gemini = FakeGemini
        cls.old_img = media_mod.generate_image
        cls.old_vid = media_mod.generate_video
        cls.old_eleven = eleven_mod.tts
        media_mod.generate_image = fake_image
        media_mod.generate_video = fake_video
        eleven_mod.tts = fake_eleven
        cls.old_budget = srv._budget
        srv._budget = lambda minutes, scene_sec=12: (N_SCENES, 85)

        s = dict(util.DEFAULT_SETTINGS)
        s.update({"geminiKeys": ["FAKE_KEY"], "paidGeminiKey": "PAID_FAKE",
                  "imageEngine": "nano3", "veoOpening": True, "imageFallback": True,
                  "voiceEngine": "free", "bgmVolume": 0.11})
        util.save_settings(s)

        job = srv.Job("첨성대", 4)
        job.base = {"shorts": True}
        srv.JOBS[job.id] = job
        cls.job = cls._run(job)

    @classmethod
    def tearDownClass(cls):
        script_mod.Gemini = cls.old_gemini
        srv._budget = cls.old_budget
        media_mod.generate_image = cls.old_img
        media_mod.generate_video = cls.old_vid
        eleven_mod.tts = cls.old_eleven
        util.OUTPUT_ROOT = cls.old_out
        util.SETTINGS_PATH = cls.old_settings_path
        util.BASE = cls.old_base
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_job_done(self):
        self.assertEqual(self.job.status, "done", msg="%s / %s" % (self.job.error,
                                                                   "\n".join(self.job.logs[-14:])))
        self.assertTrue(self.job.result.get("video"))
        self.assertEqual(len(self.job.result.get("titles") or []), 3)
        self.assertTrue(self.job.result.get("opening"))
        self.assertEqual(MEDIA_CALLS["video"].__len__(), 3)
        txt = open(os.path.join(self.job.folder, "유튜브_제목설명.txt"), encoding="utf-8").read()
        self.assertIn("[안내] 본 영상 속 장면은 AI로 재현한 이미지", txt)
        self.assertIn("[안내] 본 영상 속 장면은 AI로 재현한 이미지", self.job.result.get("description", ""))

    def test_2_ai_images(self):
        self.assertEqual(len(MEDIA_CALLS["image"]), N_SCENES)
        self.assertTrue(all(c["aspect"] == "16:9" for c in MEDIA_CALLS["image"]))
        # v2.3.16 — 기본 화풍이 '실사 시네마틱(영화 스틸)'로 올라갔다 (imageLook="editorial" 이면 옛 문구)
        first = MEDIA_CALLS["image"][0]["prompt"]
        self.assertTrue("cinematic high-definition historical documentary still" in first
                        or "modern high-definition historical documentary illustration" in first,
                        first[:200])
        self.assertEqual(self.job.stats.get("ai_images"), N_SCENES)
        self.assertGreater(self.job.stats.get("image_usd", 0), 0)
        self.assertGreater(self.job.stats.get("video_usd", 0), 0)
        cost = srv.job_cost(self.job)
        self.assertGreater(cost["total"], 0)

    def test_3_video(self):
        path = os.path.join(self.job.folder, self.job.result["video"])
        self.assertTrue(os.path.isfile(path))
        ff, fp = util.find_ffmpeg()
        p = subprocess.run([fp, "-v", "error", "-show_entries", "stream=codec_type,width,height",
                            "-show_entries", "format=duration", "-of", "json", path],
                           capture_output=True, text=True)
        d = json.loads(p.stdout)
        v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
        a = [s for s in d["streams"] if s["codec_type"] == "audio"]
        dur = float(d["format"]["duration"])
        self.assertEqual((v["width"], v["height"]), (1920, 1080))
        self.assertTrue(a, "오디오 트랙 없음")
        self.assertGreater(dur, 60)
        self.assertLess(dur, 260)

    def test_4_thumbnail(self):
        p = os.path.join(self.job.folder, "썸네일.png")
        self.assertTrue(os.path.isfile(p))
        from PIL import Image
        with Image.open(p) as im:
            self.assertEqual(im.size, (1280, 720))

    def test_5_shorts(self):
        p = os.path.join(self.job.folder, "쇼츠_예고편.mp4")
        self.assertTrue(os.path.isfile(p))
        ff, fp = util.find_ffmpeg()
        out = subprocess.run([fp, "-v", "error", "-select_streams", "v:0",
                              "-show_entries", "stream=width,height", "-of", "csv=p=0", p],
                             capture_output=True, text=True).stdout.strip()
        self.assertEqual(out.replace(" ", ""), "1080,1920")
        # v2.2.5 — 유입용 쇼츠: 1분 이내 + 본편 발췌 구간이 결과에 남는다
        dur = util.probe_duration(p, fp)
        self.assertLessEqual(round(dur, 1), 59.0)
        self.assertGreaterEqual(round(dur, 1), 20.0)
        self.assertIn("shortsSec", self.job.result)
        self.assertIn("shortsStart", self.job.result)

    def test_6_http(self):
        from http.server import ThreadingHTTPServer
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            base = "http://127.0.0.1:%d" % port
            home = urllib.request.urlopen(base + "/", timeout=10).read().decode("utf-8")
            self.assertIn("히스토리메이커", home)
            self.assertIn("자동 제작 시작", home)
            self.assertIn("유튜브 자동 업로드", home)
            self.assertIn("한 번에 끝내기", home)
            self.assertIn("원격 명령 대기 중", home)
            self.assertIn("v" + version_mod.VERSION, home)
            self.assertIn("자동 업데이트 켜짐", home)
            st = json.loads(urllib.request.urlopen(base + "/api/state", timeout=10).read())
            self.assertTrue(st["hasKey"])
            self.assertEqual(st["version"], version_mod.VERSION)
            self.assertIn("youtube", st)
            self.assertIn("auto", st)
            self.assertIn("update", st)
            self.assertIn("remote", st)
            self.assertFalse(st["remote"]["enabled"] is None)
            self.assertEqual(st["update"]["version"], version_mod.VERSION)
            self.assertTrue(st["update"]["enabled"])
            self.assertFalse(st["youtube"]["connected"])
            self.assertEqual(st["auto"]["counts"], [1, 3, 5])
            self.assertEqual(len(st["topics"]) >= 20, True)
            self.assertIn("5", st["estimates"])
            self.assertGreaterEqual(st["estimates"]["5"]["total"], 0)
            j = json.loads(urllib.request.urlopen(base + "/api/job/" + self.job.id, timeout=10).read())
            self.assertEqual(j["status"], "done")
            self.assertGreater(j["cost"]["total"], 0)
            req = urllib.request.Request(base + "/video/%s.mp4" % self.job.id,
                                         headers={"Range": "bytes=0-1023"})
            r = urllib.request.urlopen(req, timeout=10)
            self.assertEqual(r.status, 206)
            self.assertEqual(len(r.read()), 1024)
            th2 = urllib.request.urlopen(base + "/thumb/%s.png" % self.job.id, timeout=10)
            self.assertEqual(th2.headers.get_content_type(), "image/png")
            # 견적 API
            req2 = urllib.request.Request(base + "/api/estimate", method="POST",
                                          data=json.dumps({"minutes": 5, "imageEngine": "nano3"}).encode(),
                                          headers={"Content-Type": "application/json"})
            est = json.loads(urllib.request.urlopen(req2, timeout=10).read())
            self.assertEqual(est["estimate"]["scenes"], 25)
            # v2.2 원격 명령 상태
            rm = json.loads(urllib.request.urlopen(base + "/api/remote", timeout=10).read())
            self.assertTrue(rm["ok"])
            self.assertIn("lastCheck", rm["remote"])
            self.assertEqual(rm["remote"]["interval"], 15)
        finally:
            httpd.shutdown()

    def test_7_audio_quality(self):
        """내레이션+BGM 믹스가 너무 작거나 크지 않고, 클리핑이 없는지 (0원 edge-tts 경로)."""
        path = os.path.join(self.job.folder, self.job.result["video"])
        ff, _ = util.find_ffmpeg()
        p = subprocess.run([ff, "-hide_banner", "-i", path, "-af", "volumedetect",
                            "-vn", "-f", "null", "-"], capture_output=True, text=True)
        mean = maxv = None
        for line in p.stderr.splitlines():
            if "mean_volume:" in line:
                mean = float(line.split("mean_volume:")[1].split("dB")[0])
            if "max_volume:" in line:
                maxv = float(line.split("max_volume:")[1].split("dB")[0])
        self.assertIsNotNone(mean, p.stderr[-600:])
        self.assertLess(mean, -8.0)
        self.assertGreater(mean, -32.0)
        self.assertLessEqual(maxv, 0.0)

    def test_8_upload_bundle(self):
        """설명란·챔프터·고정댓글·재생목록이 비지 않고 순서가 맞는지."""
        r = self.job.result
        desc = r.get("description") or ""
        for token in ("00:00", "[안내]", "자료:"):
            self.assertIn(token, desc)
        ch = r.get("chapters") or []
        self.assertEqual(ch[0]["t"], 0)
        times = [c["t"] for c in ch[1:]]
        self.assertEqual(times, sorted(times))
        self.assertTrue(r.get("pinned_comment"))
        self.assertTrue(r.get("playlist"))
        self.assertLessEqual(len((r.get("titles") or [""])[0]), 100)
        check = r.get("narrationCheck") or {}
        self.assertEqual(check.get("scenes"), r.get("scenes"))
        self.assertIn("sentences", check)


# ================================================================== v2.1 완전 자동
YT = {"sessions": {}, "puts": [], "thumbs": [], "opens": 0}


def reset_yt():
    YT["sessions"].clear()
    YT["puts"].clear()
    YT["thumbs"].clear()
    YT["opens"] = 0


def fake_yt_http(method, url, data=None, headers=None, timeout=120):
    """유튜브 Data API 모의 서버 — 실제 업로드 코드는 그대로 돌린다."""
    headers = {str(k).lower(): v for k, v in (headers or {}).items()}
    if "oauth2.googleapis.com/token" in url:
        return 200, {}, json.dumps({"access_token": "AT", "expires_in": 3600}).encode()
    if "uploadType=resumable" in url:
        YT["opens"] += 1
        sid = "S%d" % YT["opens"]
        body = json.loads((data or b"{}").decode("utf-8"))
        YT["sessions"]["https://yt.example/session/" + sid] = body
        return 200, {"location": "https://yt.example/session/" + sid}, b"{}"
    if url.startswith("https://yt.example/session/"):
        body = YT["sessions"].get(url, {})
        YT["puts"].append({"session": url.rsplit("/", 1)[-1],
                           "range": headers.get("content-range"),
                           "bytes": len(data or b"")})
        return 200, {}, json.dumps({"id": "VID" + url.rsplit("/", 1)[-1],
                                    "snippet": {"title": (body.get("snippet") or {}).get("title", "")},
                                    "status": body.get("status") or {}}).encode()
    if "thumbnails/set" in url:
        YT["thumbs"].append(url)
        return 200, {}, b'{"items":[]}'
    return 404, {}, b'{"error":{"message":"unexpected"}}'


def fake_collect(query, log=print, progress=None, keywords=None):
    """자료 수집 모의 — 네트워크 없이 빠르게 (E2E 속도용)."""
    if progress:
        progress(100, "자료 수집 완료(모의)")
    return {"title": str(query), "namu": None,
            "ko": ("테스트 자료 본문입니다. " * 30), "en": "",
            "pages": [{"title": "위키백과 테스트", "site": "위키백과(한국어)",
                       "url": "https://ko.wikipedia.org/wiki/test"}],
            "image_queries": [str(query)], "keywords": list(keywords or [])}


# 완전 자동 E2E용 — 3장면 × 짧은 내레이션(빨리 끝나는 영상)
# v2.3.3 — 대본 관문을 통과할 만큼은 되되, 렌더가 느려지지 않게 짧게 유지한다
#  (이 시험은 1분 목표로 돌린다 → 최소 글자 수 173자)
SHORT_TEXT = ("짧은 내레이션 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다. "
              "네 번째 문장은 조금 더 깁니다. 다섯 번째 문장도 이어집니다. "
              "여섯 번째 문장에서 장면이 바뀝니다. 마지막 문장은 완결됩니다.")
SHORT_OUTLINE = {
    "title": "완전 자동 테스트 다큐", "hook": "버튼 하나로 끝날까요?",
    "scenes": [
        {"heading": "첫 장면", "keyword_ko": "첫 장면", "keyword_en": "first scene",
         "shot": "wide establishing", "imagePromptEn": "ancient observatory at dusk"},
        {"heading": "둘째 장면", "keyword_ko": "둘째 장면", "keyword_en": "second scene",
         "shot": "medium shot", "imagePromptEn": "stone blocks in golden light"},
        {"heading": "마지막 장면", "keyword_ko": "마지막 장면", "keyword_en": "last scene",
         "shot": "close-up", "imagePromptEn": "night sky over old tombs"},
    ],
}


class FakeGeminiShort(FakeGemini):
    def generate(self, prompt, max_tokens=3000, temperature=0.9, json_mode=False, tries=8):
        if "업로드 세트" in prompt:
            return super().generate(prompt, max_tokens=max_tokens, temperature=temperature,
                                    json_mode=json_mode, tries=tries)
        FakeGemini.calls.append(prompt[:60])
        if "설계도" in prompt or '"scenes"' in prompt:
            return json.dumps(SHORT_OUTLINE, ensure_ascii=False)
        parts = ["[장면: %s | %s]\n%s" % (s["keyword_ko"], s["keyword_en"], SHORT_TEXT)
                 for s in SHORT_OUTLINE["scenes"]]
        return "\n\n".join(parts)


class BatchAutoE2ETest(BaseE2E):
    """완전 자동 3편 — 실제 파이프라인(모의 그림/Gemini) + 모의 유튜브 업로드."""

    N = 3

    @classmethod
    def setUpClass(cls):
        FakeGemini.calls = []
        MEDIA_CALLS["image"].clear()
        MEDIA_CALLS["video"].clear()
        reset_yt()
        base = os.path.join(ROOT, "_e2e_tmp")
        os.makedirs(base, exist_ok=True)
        cls.tmp = tempfile.mkdtemp(prefix="hs_auto_", dir=base)
        cls.old_out, cls.old_base = util.OUTPUT_ROOT, util.BASE
        cls.old_settings_path = util.SETTINGS_PATH
        util.OUTPUT_ROOT = cls.tmp
        util.BASE = cls.tmp
        util.SETTINGS_PATH = os.path.join(cls.tmp, "설정.json")
        cls.old_gemini = script_mod.Gemini
        script_mod.Gemini = FakeGeminiShort
        cls.old_img = media_mod.generate_image
        cls.old_vid = media_mod.generate_video
        cls.old_eleven = eleven_mod.tts
        cls.old_http = yt_mod._http
        cls.old_budget = srv._budget
        cls.old_upload = auto_mod.upload_episode
        cls.old_collect = srv.src_mod.collect
        media_mod.generate_image = fake_image
        media_mod.generate_video = fake_video
        eleven_mod.tts = fake_eleven
        yt_mod._http = fake_yt_http
        srv.src_mod.collect = fake_collect
        srv._budget = lambda minutes, scene_sec=12: (3, 25)   # 자동 3편은 가볍게

        s = dict(util.DEFAULT_SETTINGS)
        s.update({"geminiKeys": ["FAKE_KEY"], "paidGeminiKey": "PAID_FAKE",
                  "imageEngine": "nano3", "veoOpening": False, "imageFallback": True,
                  "voiceEngine": "free", "bgmVolume": 0.11})
        util.save_settings(s)
        # 유튜브 연결된 상태로 만든다(모의 토큰 + 모의 HTTP)
        yt_mod.save_client({"installed": {"client_id": "test.apps.googleusercontent.com",
                                           "client_secret": "sec"}})
        util.write_json(os.path.join(cls.tmp, "youtube_token.json"),
                        {"access_token": "AT", "refresh_token": "RT",
                         "expires_at": time.time() + 9999, "channel": {"title": "테스트 채널"}})

        cls.topics = [{"title": "천 년 전 하늘을 읽은 사람들", "hook": "별을 읽은 탑"},
                      {"title": "로마 유리잔과 신라", "hook": "1500년 전 교역"},
                      {"title": "명량의 물길", "hook": "13척의 비밀"}]
        cls.plan = auto_mod.plan_batch(cls.N, "scheduled", hour=10)
        cls.batch = srv.BatchJob(cls.topics, 1, {"shorts": True, "sceneSec": 12}, cls.plan)
        srv.BATCHES[cls.batch.id] = cls.batch
        t = threading.Thread(target=srv.run_batch, args=(cls.batch,), daemon=True)
        t.start()
        deadline = time.time() + 900
        while cls.batch.status == "running" and time.time() < deadline:
            time.sleep(2)

    @classmethod
    def tearDownClass(cls):
        script_mod.Gemini = cls.old_gemini
        srv._budget = cls.old_budget
        media_mod.generate_image = cls.old_img
        media_mod.generate_video = cls.old_vid
        eleven_mod.tts = cls.old_eleven
        yt_mod._http = cls.old_http
        auto_mod.upload_episode = cls.old_upload
        srv.src_mod.collect = cls.old_collect
        util.OUTPUT_ROOT, util.BASE = cls.old_out, cls.old_base
        util.SETTINGS_PATH = cls.old_settings_path
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_1_batch_done(self):
        b = self.batch
        self.assertEqual(b.status, "done", msg="%s / %s" % (b.error, "\n".join(b.logs[-16:])))
        self.assertEqual([e["status"] for e in b.episodes], ["done"] * self.N)
        self.assertEqual(b.overall(), 100.0)
        self.assertEqual(len(MEDIA_CALLS["image"]), 3 * self.N)

    def test_2_uploads(self):
        eps = self.batch.episodes
        self.assertTrue(all(e["upload"].get("status") == "done" for e in eps), eps)
        self.assertEqual(len(YT["puts"]), 2 * self.N)          # 본편 + 쇼츠
        self.assertEqual(len(YT["thumbs"]), self.N)           # 본편 썸네일만
        self.assertEqual([e["upload"]["publishAt"] for e in eps], self.plan["slots"])
        for e in eps:
            self.assertTrue(e["upload"]["url"].startswith("https://youtu.be/"))
            self.assertTrue(e["upload"]["shorts"]["url"].startswith("https://youtu.be/"))
            self.assertTrue(e["upload"]["thumbnail"])
        # 본편 설명란: AI 안내 + 챕터, 쇼츠 설명란: 본편 링크
        main1 = YT["sessions"]["https://yt.example/session/S1"]
        shorts1 = YT["sessions"]["https://yt.example/session/S2"]
        self.assertIn("AI", main1["snippet"]["description"])
        self.assertIn("00:00", main1["snippet"]["description"])
        self.assertIn("youtu.be/VIDS1", shorts1["snippet"]["description"])
        self.assertIn("#Shorts", shorts1["snippet"]["title"])
        self.assertEqual(main1["status"]["privacyStatus"], "private")

    def test_3_history_and_folders(self):
        hist = auto_mod.load_history()
        self.assertEqual(len(hist), self.N)
        self.assertTrue(all(h.get("videoId") for h in hist))
        self.assertTrue(all(h.get("publishAt") for h in hist))
        ep = self.batch.episodes[0]
        for n in ("본편.mp4", "쇼츠_예고편.mp4", "썸네일.png", "유튜브_제목설명.txt", "메타.json"):
            self.assertTrue(os.path.isfile(os.path.join(ep["folder"], n)), n)

    def test_4_http_batch_state(self):
        from http.server import ThreadingHTTPServer
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            base = "http://127.0.0.1:%d" % port
            st = json.loads(urllib.request.urlopen(base + "/api/batch/" + self.batch.id, timeout=10).read())
            self.assertEqual(st["status"], "done")
            self.assertEqual(st["count"], self.N)
            self.assertEqual(len(st["episodes"]), self.N)
            self.assertEqual(st["action"], "scheduled")
            yt = json.loads(urllib.request.urlopen(base + "/api/youtube/status", timeout=10).read())
            self.assertTrue(yt["youtube"]["connected"])
            self.assertEqual(yt["youtube"]["channel"]["title"], "테스트 채널")
            # 잘못된 자동 시작은 막힌다 (주제가 아니라 키/엔진 문제는 아니므로 409/400 확인)
            bad = urllib.request.Request(base + "/api/upload", method="POST",
                                         data=json.dumps({"id": "none"}).encode(),
                                         headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(bad, timeout=10)
                self.fail("없는 작업 업로드는 400이어야 한다")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 400)
        finally:
            httpd.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)