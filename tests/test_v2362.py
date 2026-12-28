# -*- coding: utf-8 -*-
"""v2.3.62 — 🔊 오디오 잡음(지지직) 제거 + 음량 보정 원격 수리 (kind: "audio_fix").

성재님 2026-12-28 — 머니체크 TV 쇼츠 `eNTiJ63Bnu4` "잡음이있어" → "지지직거리는소리" → "수정해서 다시올려"
  · 기존 공개본·기존 파일은 건드리지 않고, 소리만 필터로 고친 새 파일을 만들어 일부공개로 새로 올린다
  · audio_norm.cleanup_filter / final_af — highpass 70 · lowpass 14000 · afftdn · loudnorm -14 LUFS · alimiter
  · video._mux_audio · 쇼츠 굽기(make_shorts · make_card_shorts)가 이 체인을 쓴다
  · engine/audio_fix.py · remote_cmd kind audio_fix · 서버 _remote_audio_fix_task

    python -m unittest tests.test_v2362 -v
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import audio_fix as af                   # noqa: E402
from engine import audio_norm as an                  # noqa: E402
from engine import channels as ch_mod                # noqa: E402
from engine import remote_cmd as rc                  # noqa: E402
from engine import util                              # noqa: E402
from engine import version as version_mod            # noqa: E402

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)

TITLE = "5060 매달 15만원 손해 보는 연금 건보료 실수 5가지"
MAIN_ID = "cpWM5NRCucU"
SHORTS_ID = "eNTiJ63Bnu4"
FOLDER_NAME = "2026-12-26_1349_대한민국 제21대 대통령 선거"


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2362", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _cmd(**kw):
    base = {"id": "2026-12-28-audiofix-test", "kind": "audio_fix", "approved": True,
            "folder": FOLDER_NAME, "channelId": "moneycheck", "target": "shorts",
            "publishMode": "youtube_unlisted", "upload": True, "minVersion": "2.3.62"}
    base.update(kw)
    return base


def _make_sound_wav(path, sec=3.0, sr=48000):
    """찢어지고(클리핑) 지지직(급점프)까지 섞인 시험용 소리."""
    import numpy as np
    n = int(sec * sr)
    t = np.arange(n) / float(sr)
    x = 0.35 * np.sin(2 * np.pi * 300.0 * t) + 0.12 * np.sin(2 * np.pi * 900.0 * t)
    # 가운데 0.3초는 정격을 넘겨 찢어지게 (클리핑)
    a, b = int(1.0 * sr), int(1.3 * sr)
    x[a:b] = 2.6 * np.sin(2 * np.pi * 300.0 * t[a:b])
    # 지지직 — 짧은 급점프 몇 개
    rng = np.random.default_rng(7)
    for k in range(8):
        i = int((0.25 + 0.3 * k) * sr)
        if i + 40 < n:
            x[i:i + 40] += rng.normal(0, 0.45, 40)
    x = np.clip(x, -1.0, 1.0)
    data = (x * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return path


def _make_episode_mp4(folder, name, sec=3.0, w=320, h=568):
    """시험용 짧은 세로 영상 + 위에서 만든 찢어진 소리."""
    os.makedirs(folder, exist_ok=True)
    wav = os.path.join(folder, "_t.wav")
    _make_sound_wav(wav, sec=sec)
    out = os.path.join(folder, name)
    subprocess.run([FFMPEG, "-v", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=%dx%d:rate=24:duration=%.2f" % (w, h, sec),
                    "-i", wav, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    os.remove(wav)
    return out


# ================================================================== ① 검증
class ValidateTest(unittest.TestCase):
    def test_ok_defaults(self):
        c = _cmd()
        c.pop("publishMode")
        v = af.validate(c)
        self.assertTrue(v["ok"], v)
        self.assertEqual(v["target"], "shorts")
        self.assertEqual(v["action"], "unlisted")
        self.assertFalse(v["analysisOnly"])

    def test_wrong_kind(self):
        v = af.validate(_cmd(kind="reshorts_task"))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "wrong_kind")

    def test_upload_guard_strict_true(self):
        v = af.validate(_cmd(upload=False))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "upload_not_allowed")
        c = _cmd()
        c.pop("upload")
        self.assertEqual(af.validate(c)["code"], "upload_not_allowed")

    def test_analysis_only_needs_no_upload(self):
        c = _cmd(analysisOnly=True)
        c.pop("upload")
        v = af.validate(c)
        self.assertTrue(v["ok"], v)
        self.assertTrue(v["analysisOnly"])

    def test_main_is_analysis_only(self):
        v = af.validate(_cmd(target="main", upload=True))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "main_upload_blocked")
        c = _cmd(target="main", analysisOnly=True)
        c.pop("upload")
        self.assertTrue(af.validate(c)["ok"])

    def test_bad_target_and_publish_mode(self):
        self.assertEqual(af.validate(_cmd(target="전체"))["code"], "bad_target")
        self.assertEqual(af.validate(_cmd(publishMode="바로공개"))["code"], "unsupported_publish_mode")
        self.assertEqual(af.validate(_cmd(publishMode="youtube_schedule"))["code"], "publish_at_missing")

    def test_target_missing(self):
        c = _cmd()
        for k in ("folder", "videoId", "shortsId", "taskId"):
            c.pop(k, None)
        self.assertEqual(af.validate(c)["code"], "target_missing")


# ================================================================== ② 명령 파싱
class NormalizeTest(unittest.TestCase):
    def test_parse_audio_fix_payload(self):
        payload = json.dumps({"approved": True, "commands": [
            {"id": "af-1", "kind": "audio_fix", "approved": True, "folder": FOLDER_NAME,
             "videoId": MAIN_ID, "channelId": "moneycheck", "target": "shorts",
             "analysisOnly": True, "upload": True, "publishMode": "youtube_unlisted",
             "minVersion": "2.3.62", "note": "잡음 수리"}]}, ensure_ascii=False)
        cmds = rc.parse_payload(payload)
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["kind"], "audio_fix")
        self.assertTrue(c["supported"])
        self.assertEqual(c["folder"], FOLDER_NAME)
        self.assertEqual(c["videoId"], MAIN_ID)
        self.assertEqual(c["channelId"], "moneycheck")
        self.assertEqual(c["target"], "shorts")
        self.assertTrue(c["analysisOnly"])
        self.assertTrue(c["upload"])
        self.assertEqual(c["minVersion"], "2.3.62")
        self.assertEqual(c["action"], "unlisted")

    def test_aliases_and_label(self):
        for alias in ("audiofix", "audio_clean", "noise_fix", "잡음제거", "오디오수리"):
            self.assertEqual(rc.KIND_ALIASES.get(alias), "audio_fix", alias)
        self.assertIn("audio_fix", rc.KINDS)
        lab = rc.command_label(_cmd())
        self.assertIn("오디오 잡음 수리", lab)
        self.assertIn("쇼츠", lab)
        lab2 = rc.command_label(_cmd(analysisOnly=True))
        self.assertIn("오디오 재기만", lab2)

    def test_target_not_swallowed_as_folder(self):
        # target: shorts 는 폴더가 아니라 대상 선택 — folder 가 없으면 folder 는 비어야 한다
        cmds = rc.parse_payload([{"id": "x", "kind": "audio_fix", "approved": True,
                                  "target": "shorts", "videoId": MAIN_ID}])
        self.assertEqual(cmds[0]["folder"], "")
        self.assertEqual(cmds[0]["target"], "shorts")
        # 예전처럼 target 을 폴더로 넘기는 명령은 그대로 폴더로
        cmds2 = rc.parse_payload([{"id": "y", "kind": "repack", "approved": True,
                                   "target": "2026-12-27_1911_아파트"}])
        self.assertEqual(cmds2[0]["folder"], "2026-12-27_1911_아파트")


# ================================================================== ③ 필터 문자열
class FilterTest(unittest.TestCase):
    def test_cleanup_and_final_af(self):
        c = an.cleanup_filter()
        self.assertIn("highpass=f=70", c)
        self.assertIn("lowpass=f=14000", c)
        self.assertIn("afftdn=nr=12:nf=-25:tn=0", c)
        f = an.final_af("afade=t=out:st=10.00:d=2")
        self.assertTrue(f.startswith("afade=t=out:st=10.00:d=2,highpass=f=70,lowpass=f=14000,"))
        self.assertIn("loudnorm=I=-14.0:LRA=11.0:TP=-1.5", f)
        self.assertIn("alimiter=limit=0.891:level=0:latency=1", f)
        self.assertIn("aresample=48000,alimiter=", f)
        self.assertNotIn("anull", an.final_af("anull"))
        self.assertTrue(an.is_loudnorm_chain(f))
        # v2.3.57 mux_af 계약은 그대로 (옛 시험 보호)
        self.assertEqual(an.mux_af(""), "loudnorm=I=-14.0:LRA=11.0:TP=-1.0")

    def test_choose_filter_adaptive(self):
        clean = af.choose_filter({"clippedSamples": 0, "peakDb": -3.0, "truePeak": -2.5,
                                  "clickEvents": 0, "clicksPerMin": 0})
        self.assertNotIn("adeclip", clean)
        self.assertNotIn("adeclick", clean)
        self.assertIn("highpass=f=70", clean)
        self.assertIn("afftdn", clean)
        self.assertIn("loudnorm=I=-14.0:TP=-1.5:LRA=11", clean)
        self.assertIn("aresample=48000,alimiter=limit=0.891:level=0:latency=1", clean)
        self.assertTrue(clean.endswith("alimiter=limit=0.891:level=0:latency=1"))
        clip = af.choose_filter({"clippedSamples": 120, "peakDb": 0.0, "truePeak": 0.2,
                                 "clickEvents": 0})
        self.assertIn("adeclip=", clip)
        self.assertIn("adeclick=", clip)
        self.assertLess(clip.index("highpass"), clip.index("adeclip"))
        self.assertLess(clip.index("adeclick"), clip.index("afftdn"))
        self.assertLess(clip.index("afftdn"), clip.index("loudnorm"))
        # 지지직만 있고 클리핑은 없으면 adeclick 만
        click = af.choose_filter({"clippedSamples": 0, "peakDb": -2.0, "truePeak": -1.8,
                                  "clickEvents": 6, "clicksPerMin": 120.0})
        self.assertIn("adeclick=", click)
        self.assertNotIn("adeclip", click)
        # 직접 지정한 필터는 그대로
        self.assertEqual(af.choose_filter({"clippedSamples": 5}, override="anull"), "anull")

    def test_video_mux_uses_clean_chain(self):
        src = _read("engine/video.py")
        self.assertIn("_an_mod.final_af(af)", src)
        self.assertIn("cleanup_prefix", src)
        self.assertGreaterEqual(src.count("_shorts_audio_af("), 4)


# ================================================================== ④ 진짜 ffmpeg 로 소리 재기·수리
@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg 없음")
class SoundTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2362_snd_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_analysis_detects_clipping_and_clicks(self):
        # WAV 를 직접 잰다 — AAC 인코딩은 찢어진 봉우리를 뭉개 버려서 클리핑이 안 보일 수 있다
        wav = _make_sound_wav(os.path.join(self.td, "s.wav"))
        st = af.analyze_file(wav, FFMPEG, FFPROBE)
        self.assertTrue(st["ok"], st)
        self.assertGreater(st["clippedSamples"], 0)
        self.assertGreater(st["clickEvents"], 0)
        self.assertIsNotNone(st["lufs"])
        self.assertIsNotNone(st["truePeak"])
        self.assertIn("bandPct", st)
        # 영상 파일도 채널 그대로 잰다 — 같게 맞춘 스테레오(L=R)를 -ac 1 로 줄이면 +3 dB 로 부풀던 것
        mp4 = _make_episode_mp4(self.td, "a.mp4")
        st2 = af.analyze_file(mp4, FFMPEG, FFPROBE)
        self.assertTrue(st2["ok"], st2)
        self.assertEqual(st2["probe"]["width"], 320)
        self.assertEqual(st2["channels"], 2)
        self.assertLessEqual(st2["peakDb"], 0.05, "스테레오 실제 피크가 0 dB 를 넘으면 안 된다")

    def test_clean_file_removes_clipping_and_hits_lufs(self):
        p = _make_episode_mp4(self.td, "a.mp4")
        before = af.analyze_file(p, FFMPEG, FFPROBE)
        af_str = af.choose_filter(before)
        out = os.path.join(self.td, "fixed.mp4")
        cl = af.clean_file(p, out, FFMPEG, FFPROBE, af_str)
        self.assertTrue(cl["ok"], cl)
        after = af.analyze_file(out, FFMPEG, FFPROBE)
        self.assertTrue(after["ok"], after)
        # 영상 스트림은 그대로 (크기·길이 같음)
        self.assertEqual((after["probe"]["width"], after["probe"]["height"]), (320, 568))
        self.assertAlmostEqual(after["probe"]["duration"], before["probe"]["duration"], delta=0.35)
        # 소리는 좋아졌다 — 클리핑 0 · 피크 -1dB 아래 · 음량 -14 LUFS 근처
        self.assertEqual(after["clippedSamples"], 0)
        self.assertLessEqual(after["truePeak"], -0.9)
        self.assertAlmostEqual(after["lufs"], -14.0, delta=1.5)
        self.assertLessEqual(after["hfAbove8kPct"], before["hfAbove8kPct"] + 0.5)
        # 원본 파일은 그대로
        self.assertTrue(os.path.isfile(p))

    def test_shorts_render_uses_clean_audio_prefix(self):
        from engine import video as video_mod
        src = os.path.join(self.td, "main.mp4")
        _make_episode_mp4(self.td, "main.mp4", sec=2.0, w=640, h=360)
        out = os.path.join(self.td, "short.mp4")
        video_mod.make_shorts(src, out, FFMPEG, 0.0, 1.5, keep_top=0.8)
        self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 5000)
        self.assertTrue(af.probe_audio(out, FFPROBE)["hasAudio"])


# ================================================================== ⑤ 실행 (mock 업로더 · 진짜 ffmpeg)
@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg 없음")
class RunTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2362_run_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.old = (util.SETTINGS_PATH, util.BASE, util.OUTPUT_ROOT)
        util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util.BASE = self.td
        util.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(self._restore)
        util.write_json(util.SETTINGS_PATH, {"mode": "health"})
        self.folder = os.path.join(self.td, "영상", "머니체크TV", FOLDER_NAME)
        os.makedirs(self.folder, exist_ok=True)
        self.shorts = _make_episode_mp4(self.folder, af.SHORTS_NAME, sec=3.0)
        self.main = _make_episode_mp4(self.folder, af.MAIN_NAME, sec=3.0)
        self.main_sha = self._sha(self.main)
        self.shorts_sha = self._sha(self.shorts)
        util.write_json(os.path.join(self.folder, "메타.json"), {
            "title": TITLE, "titles": [TITLE], "mode": "health", "preset": "squat",
            "description": "설명 첫 문장.", "hashtags": ["#연금", "#건강보험료"],
            "tags": ["연금", "건보료"], "duration": 740})
        util.write_json(os.path.join(self.folder, "검수보고.json"), {
            "kind": "히스토리메이커 쇼츠 재굽기 보고", "version": "2.3.49", "title": TITLE,
            "channelId": "moneycheck", "channelName": "머니체크 TV", "mode": "health",
            "folder": self.folder, "shorts": af.SHORTS_NAME, "shortsSec": 3.0,
            "shortsUrl": "https://youtu.be/%s" % SHORTS_ID, "youtubeUrl": "https://youtu.be/%s" % MAIN_ID,
            "upload": {"status": "done", "action": "unlisted", "videoId": SHORTS_ID,
                       "url": "https://youtu.be/%s" % SHORTS_ID, "privacy": "unlisted"}})
        self.uploads = []
        self.calls = []
        self.prof = ch_mod.resolve(util.load_settings(), "moneycheck")

    def _restore(self):
        util.SETTINGS_PATH, util.BASE, util.OUTPUT_ROOT = self.old

    @staticmethod
    def _sha(p):
        import hashlib
        h = hashlib.sha1()
        with open(p, "rb") as f:
            h.update(f.read())
        return h.hexdigest()

    def _fns(self, preview=False, **over):
        prof = self.prof

        def status_fn(mode, ch_arg):
            self.calls.append(("status", mode, ch_arg))
            return {"connected": True, "state": "ok", "tokenPresent": True}

        def token_reader(mode, ch_arg):
            return {"channel": {"id": prof.get("youtube_channel_id"), "title": prof.get("name")}}

        def token_fn(mode, ch_arg):
            self.calls.append(("token", mode, ch_arg))
            return "TOKEN-MONEY"

        def upload_fn(path, title, description, tags, privacy, publish_at, token, log):
            self.calls.append(("upload", title, privacy, token))
            self.uploads.append({"path": path, "title": title, "description": description,
                                 "tags": tags, "privacy": privacy, "publish_at": publish_at,
                                 "token": token})
            return {"videoId": "NEWFIX12345", "url": "https://youtu.be/NEWFIX12345",
                    "privacy": privacy, "publishAt": publish_at or ""}

        kw = dict(settings=util.load_settings(), base=self.td,
                  ledger_path_=af.ledger_path(self.td), status_fn=status_fn,
                  token_fn=token_fn, token_reader=token_reader, upload_fn=upload_fn,
                  publish_preview=preview)
        kw.update(over)
        return kw

    def test_analysis_only_reports_without_touching(self):
        res = af.run(_cmd(analysisOnly=True, upload=False), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "analyzed")
        rep = res["report"]
        self.assertTrue(rep["analysisOnly"])
        self.assertTrue(rep["before"]["ok"])
        self.assertIsNotNone(rep["before"]["lufs"])
        self.assertGreater(rep["before"]["peakDb"], -30)
        self.assertTrue(rep["mainBefore"]["ok"])
        self.assertEqual(rep["upload"], {})
        self.assertEqual(self.uploads, [])
        # 파일은 그대로 — 새 파일도 없다
        self.assertEqual(self._sha(self.shorts), self.shorts_sha)
        self.assertEqual(self._sha(self.main), self.main_sha)
        self.assertFalse(os.path.isfile(os.path.join(self.folder, af.FIXED_NAME)))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, af.REPORT_JSON)))

    def test_fix_uploads_unlisted_and_keeps_original(self):
        res = af.run(_cmd(), **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "fixed")
        self.assertEqual(res["url"], "https://youtu.be/NEWFIX12345")
        self.assertEqual(len(self.uploads), 1)
        up = self.uploads[0]
        self.assertEqual(up["privacy"], "unlisted")
        self.assertEqual(up["token"], "TOKEN-MONEY")
        self.assertTrue(up["title"].endswith("#Shorts"))
        self.assertIn(MAIN_ID, up["description"])
        self.assertEqual(os.path.basename(up["path"]), af.FIXED_NAME)
        # 채널 토큰은 머니체크 것으로
        self.assertIn(("token", "health", "moneycheck"), self.calls)
        # 새 파일은 옆에 생기고, 원본 쇼츠·본편은 그대로
        fixed = os.path.join(self.folder, af.FIXED_NAME)
        self.assertTrue(os.path.isfile(fixed))
        self.assertEqual(self._sha(self.shorts), self.shorts_sha)
        self.assertEqual(self._sha(self.main), self.main_sha)
        rep = res["report"]
        self.assertTrue(rep["after"]["ok"])
        self.assertEqual(rep["after"]["clippedSamples"], 0)
        self.assertAlmostEqual(rep["after"]["lufs"], -14.0, delta=1.5)
        self.assertLessEqual(rep["after"]["truePeak"], -0.9)
        self.assertEqual(rep["upload"]["url"], "https://youtu.be/NEWFIX12345")
        self.assertEqual(rep["previous"]["shortsUrl"], "https://youtu.be/%s" % SHORTS_ID)
        self.assertEqual(rep["previous"]["mainUrl"], "https://youtu.be/%s" % MAIN_ID)
        # 원장에 남아 같은 폴더는 두 번 수리하지 않는다
        led = af.load_ledger(af.ledger_path(self.td))
        self.assertIn("%s|shorts" % FOLDER_NAME, led)
        res2 = af.run(_cmd(id="2026-12-28-audiofix-test-2"), **self._fns())
        self.assertTrue(res2.get("skipped"), res2)
        self.assertEqual(res2["code"], "already_fixed")
        self.assertEqual(len(self.uploads), 1)
        # force:true 이면 다시
        res3 = af.run(_cmd(id="2026-12-28-audiofix-test-3", force=True), **self._fns())
        self.assertTrue(res3["ok"] and not res3.get("skipped"), res3)
        self.assertEqual(len(self.uploads), 2)

    def test_oauth_missing_blocks_upload(self):
        def status_fn(mode, ch_arg):
            return {"connected": False, "state": "none", "tokenPresent": False}
        res = af.run(_cmd(), **self._fns(status_fn=status_fn))
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_missing")
        self.assertEqual(self.uploads, [])
        self.assertFalse(os.path.isfile(os.path.join(self.folder, af.FIXED_NAME)))

    def test_preview_push_has_report_and_samples(self):
        pushed = []

        def fake_push(rep, files, settings, log=None):
            pushed.append((dict(rep), dict(files)))
            return {"ok": True, "folder": "sync/history_previews/x_audiofix", "commit": "c1",
                    "error": ""}

        old = af._push_preview
        af._push_preview = fake_push
        self.addCleanup(lambda: setattr(af, "_push_preview", old))
        res = af.run(_cmd(), **self._fns(preview=True))
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(pushed), 1)
        rep, files = pushed[0]
        self.assertIn(af.REPORT_JSON, files)
        self.assertIn(af.REPORT_MD, files)
        mp3s = [k for k in files if k.endswith(".mp3")]
        self.assertTrue(len(mp3s) >= 3, list(files))
        self.assertTrue(any("원본" in k for k in mp3s), mp3s)
        self.assertTrue(any("수리" in k for k in mp3s), mp3s)
        self.assertTrue(any("본편" in k for k in mp3s), mp3s)
        self.assertTrue(res["report"]["preview"]["ok"])
        # 3MB 넘는 파일은 GitHub 로 올리지 않는다
        ghf, folder = af.share_gh_files({"id": "x", "title": TITLE},
                                        {"a.json": b"{}", "big.bin": b"0" * (3 * 1024 * 1024 + 1)})
        names = [p.split("/")[-1] for p, _ in ghf]
        self.assertIn("a.json", names)
        self.assertNotIn("big.bin", names)
        self.assertTrue(folder.startswith("sync/history_previews/"))

    def test_folder_lookup_by_video_id(self):
        # folder 없이 본편 videoId 만으로도 폴더를 찾는다
        util.write_json(os.path.join(self.td, "제작이력.json"), [
            {"title": TITLE, "folder": self.folder, "videoId": MAIN_ID, "shortsId": SHORTS_ID,
             "channelId": "moneycheck", "created": "2026-12-26 14:45:11"}])
        c = _cmd(analysisOnly=True)
        c.pop("folder")
        c["videoId"] = MAIN_ID
        res = af.run(c, **self._fns())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "analyzed")


# ================================================================== ⑥ 서버 배선 · 안전
class WiringTest(unittest.TestCase):
    def test_server_dispatch_and_module(self):
        src = _read("서버.py")
        self.assertIn("def _remote_audio_fix_task(cmd):", src)
        self.assertIn('if kind == "audio_fix":', src)
        self.assertIn("from engine import audio_fix as af_mod", src)
        self.assertIn("af_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,", src)

    def test_no_delete_calls_in_audio_fix(self):
        src = _read("engine/audio_fix.py")
        for bad in ("videos().delete", "videos.delete", ".delete(", "delete_video"):
            self.assertNotIn(bad, src, bad)

    def test_version_and_release_artifacts(self):
        self.assertGreaterEqual(tuple(int(x) for x in version_mod.VERSION.split(".")), (2, 3, 62))
        vj = util.read_json(os.path.join(ROOT, "version.json"), {})
        self.assertEqual(vj.get("version"), version_mod.VERSION)
        self.assertIn("audio_fix", json.dumps(vj, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
