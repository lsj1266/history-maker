# -*- coding: utf-8 -*-
"""v2.3.51 — 🛠 영상공장 화질·썸네일 매칭 수리 (일상·도시 원리 1호 파일럿 "화질이 떨어져").

성재님 2026-12-26 — `알고보면 TV` 「일상·도시 원리」 1호 파일럿(auto261226-185112-103 · v2.3.50 ·
2026-12-26_1851 · Vb1A6HAA-R4)이 "화질이 떨어져" → 원인 확인 후 "그래" 승인.

  ① 1080p 고화질 인코딩 — 본편 1920×1080·718초·240,095,592 bytes(2.67 Mbps).
     libx264 기본 CRF 23 → 묶음 crf16·fast·maxrate 16M·bufsize 32M · 자막 굽기 crf16 ·
     하드 컷(xfade=0) 병합은 concat 스트림 복사(-c copy, 세대 손실 0).
  ② 썸네일 배경 주제 일치 — 제목·주제 핵심어(엘리베이터→elevator) 직접 일치 앞쪽 고해상도 컷 최우선,
     시골·자연 풍경 태그(meadow·countryside·farm·barn·cabin·field …) 배경 제외.
  ③ OFFTOPIC_WORDS 강화 — cabin·barn·shed·meadow·farm·faucet·countryside·hut 등
     시골·자연·생활 소품 후보 감점 3(제외).
  ④ 버전 2.3.50 → 2.3.51 · dist ZIP · 기존 테스트 통과.

    python -m unittest tests.test_v2351 -v
"""
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import curiosity as cu            # noqa: E402
from engine import remote_cmd as rc           # noqa: E402
from engine import thumbnail as thumb_mod     # noqa: E402
from engine import updater as updater_mod     # noqa: E402
from engine import version as version_mod     # noqa: E402
from engine import video as video_mod         # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
REMAKE_ID = "2026-12-26-remake-pilot1-elevator-v2351"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, w=1920, h=1080, luma=150):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma - 10, luma - 20)).save(path, "JPEG", quality=88)
    return path


# ---------------------------------------------------------------- ① 버전 · 배포
class VersionTest(unittest.TestCase):
    def test_version_is_2351_and_version_json(self):
        # v2.3.52 — 이후 버전에서도 통과하도록 '이상'으로 확인한다(v2.3.50 이 test_v2349 에 한 것과 같은 방식)
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 51))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2351(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.51 자세히", readme)
        self.assertIn("1080p 고화질", readme)
        self.assertIn("pick_thumbnail_photo", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/video.py", "engine/curiosity.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        v = _read("engine/video.py")
        self.assertIn("ENCODE_CRF = \"16\"", v)
        self.assertIn("ENCODE_PRESET = \"fast\"", v)
        self.assertIn("ENCODE_MAXRATE = \"16M\"", v)
        self.assertIn("ENCODE_BUFSIZE = \"32M\"", v)
        self.assertIn("def _concat_copy(", v)
        srv = _read("서버.py")
        self.assertIn("curiosity_mod.pick_thumbnail_photo(", srv)
        self.assertIn("if curiosity_mod.is_curiosity_preset(preset):", srv)


# ---------------------------------------------------------------- ② 고화질 인코딩
class EncodeQualityTest(unittest.TestCase):
    def test_constants_raised_from_old_values(self):
        # 전: 묶음 crf20·veryfast·maxrate 6M → 병합 crf22·veryfast·maxrate 5M (2.67 Mbps)
        self.assertEqual(video_mod.ENCODE_CRF, "16")
        self.assertEqual(video_mod.ENCODE_PRESET, "fast")
        self.assertEqual(video_mod.ENCODE_MAXRATE, "16M")
        self.assertEqual(video_mod.ENCODE_BUFSIZE, "32M")
        self.assertEqual(video_mod.BURN_CRF, "16")
        self.assertEqual(video_mod.BURN_PRESET, "fast")
        self.assertEqual(video_mod.MERGE_CRF, "17")
        self.assertEqual(video_mod.SIMPLE_CRF, "16")
        # libx264 기본 CRF(23) 보다 확실히 낮고, veryfast 보다 촘촘한 preset
        self.assertLess(int(video_mod.ENCODE_CRF), 18)
        self.assertIn(video_mod.ENCODE_PRESET, ("fast", "medium"))

    def test_encode_cmd_uses_new_settings(self):
        cmd = video_mod._encode_cmd("ffmpeg", [("image", "a.png")], [0], "[0:v]null[v]",
                                    "v", 3.0, "out.mp4", stills={})
        joined = " ".join(cmd)
        self.assertIn("-crf 16", joined)
        self.assertIn("-preset fast", joined)
        self.assertIn("-maxrate 16M", joined)
        self.assertIn("-bufsize 32M", joined)
        self.assertNotIn("veryfast", joined)
        mcmd = video_mod._merge_cmd("ffmpeg", ["a.mp4", "b.mp4"], "", "v", 3.0, "m.mp4")
        mj = " ".join(mcmd)
        self.assertIn("-crf 17", mj)
        self.assertIn("-preset fast", mj)
        self.assertNotIn("veryfast", mj)
        self.assertNotIn("crf 22", mj)

    def test_xfade_zero_merge_is_stream_copy(self):
        """v2.3.51 — 하드 컷(xfade=0) 병합은 재인코딩 없이 concat 스트림 복사."""
        try:
            ffmpeg, ffprobe = video_mod.find_ffmpeg(lambda *_: None)
        except Exception:
            self.skipTest("ffmpeg 없음")
        td = tempfile.mkdtemp(prefix="hm2351_cc_")
        self.addCleanup(shutil.rmtree, td, True)
        files = []
        for k, col in enumerate((60, 140)):
            p = os.path.join(td, "b%d.mp4" % k)
            subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                            "-i", "color=c=0x%02x%02x%02x:s=1920x1080:r=25:d=1.5" % (col, col, col),
                            "-c:v", "libx264", "-preset", video_mod.ENCODE_PRESET,
                            "-crf", video_mod.ENCODE_CRF, "-pix_fmt", "yuv420p",
                            "-threads", "2", "-an", p], check=True, capture_output=True)
            files.append("b%d.mp4" % k)
        logs = []
        out = video_mod._xfade_merge(ffmpeg, ffprobe, td, files, "merged.mp4",
                                     log=lambda m: logs.append(m), progress=None,
                                     should_stop=None, xfade=0.0)
        self.assertEqual(out, "merged.mp4")
        self.assertTrue(any("무손실 복사" in m or "무손실" in m for m in logs), logs)
        ok, info = video_mod.check_video(os.path.join(td, out), ffprobe, need_audio=False)
        self.assertTrue(ok, info)
        self.assertAlmostEqual(float(info.get("duration") or 0), 3.0, delta=0.35)
        # 재인코딩이며 concat 필터로 다시 굽지 않는다 (스트림 복사 = 화질 세대 손실 0)
        self.assertTrue(os.path.isfile(os.path.join(td, "merge_list_merged.txt")))

    def test_render_xfade_zero_merges_batches_losslessly(self):
        """_render_main: 장면 5개(2묶음) xfade=0 → 병합이 무손실 복사로 이어지고 길이가 유지된다."""
        try:
            ffmpeg, ffprobe = video_mod.find_ffmpeg(lambda *_: None)
        except Exception:
            self.skipTest("ffmpeg 없음")
        td = tempfile.mkdtemp(prefix="hm2351_rm_")
        self.addCleanup(shutil.rmtree, td, True)
        imgs = []
        for i in range(5):
            p = os.path.join(td, "s%d.png" % i)
            from PIL import Image
            Image.new("RGB", (1920, 1080), (60 + i * 30, 90, 120)).save(p)
            imgs.append(p)
        plan = [{"image": imgs[i], "duration": 1.2} for i in range(5)]
        wav = os.path.join(td, "a.wav")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "anullsrc=r=48000:cl=stereo", "-t", "6.2", wav], check=True)
        logs = []
        final = video_mod.render(plan, td, wav, log=logs.append, grade="null",
                                 motion=False, first_boost=False, xfade=0.0)
        self.assertTrue(any("무손실 복사" in m for m in logs), logs)
        ok, info = video_mod.check_video(final, ffprobe)
        self.assertTrue(ok, info)
        self.assertEqual(int(info.get("width") or 0), 1920)
        self.assertAlmostEqual(float(info.get("duration") or 0), 6.0, delta=0.5)


# ---------------------------------------------------------------- ③ 썸네일 배경 주제 일치
class ThumbnailMatchTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2351_th_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _pilot_records(self):
        """1호 파일럿 실제 오매칭 재현 — 1번 컷은 엘리베이터, 뒤쪽에 시골 초원 도로·오두막·헛간·수도꼭지."""
        return [
            {"path": _solid(os.path.join(self.td, "1_elevator.jpg")),
             "query": "elevator shaft", "tags": "elevator, shaft, glass, architecture, steel",
             "text": "15층 높이면 아스팔트 바닥까지", "scene": 0, "cut_no": 1},
            {"path": _solid(os.path.join(self.td, "9_countryside.jpg"), 2048, 1152),
             "query": "road surface", "tags": "road, countryside, meadow, grass, sky",
             "text": "아스팔트 도로 위", "scene": 3, "cut_no": 9},
            {"path": _solid(os.path.join(self.td, "14_cabin.jpg")),
             "query": "water pipe", "tags": "cabin, hut, forest, house",
             "text": "배관 어딘가", "scene": 5, "cut_no": 14},
            {"path": _solid(os.path.join(self.td, "17_barn.jpg")),
             "query": "rooftop", "tags": "red, barn, roof, farm",
             "text": "옥상 구조", "scene": 6, "cut_no": 17},
            {"path": _solid(os.path.join(self.td, "19_faucet.jpg")),
             "query": "tap water", "tags": "faucet, tap, water, drop",
             "text": "수도꼭지", "scene": 7, "cut_no": 19},
        ]

    def test_subject_words_from_title(self):
        subj = cu.subject_words(TITLE, TITLE)
        self.assertEqual(subj[0], "elevator")
        self.assertIn("shaft", subj)
        self.assertIn("cable", subj)
        self.assertIn("승강기", [k for k, _ in cu.KO_EN])
        self.assertEqual(cu.subject_words("아파트 승강기, 케이블이 끊어지면?", "")[0], "elevator")

    def test_pick_thumbnail_prefers_elevator_opening_cut(self):
        recs = self._pilot_records()
        logs = []
        picked = cu.pick_thumbnail_photo(recs, title=TITLE, topic=TITLE, log=logs.append)
        self.assertEqual(picked, recs[0]["path"])
        self.assertTrue(logs and "elevator" in logs[0], logs)

    def test_scenery_backgrounds_are_excluded(self):
        recs = self._pilot_records()
        subj = cu.subject_words(TITLE, TITLE)
        for r in recs[1:]:
            score, why = cu.thumbnail_photo_score(r, subj, r["scene"])
            self.assertEqual(score, -1.0, (r["tags"], score, why))
            self.assertTrue(cu.scenery_hits(r), r["tags"])
        score0, why0 = cu.thumbnail_photo_score(recs[0], subj, 0)
        self.assertGreater(score0, 5.0)
        self.assertIn("elevator", why0)

    def test_only_scenery_candidates_gives_empty(self):
        recs = self._pilot_records()[1:]
        self.assertEqual(cu.pick_thumbnail_photo(recs, title=TITLE, topic=TITLE), "")

    def test_opening_cut_wins_over_later_and_lowres_loses(self):
        a = {"path": _solid(os.path.join(self.td, "a.jpg")), "query": "elevator shaft",
             "tags": "elevator, shaft", "scene": 0, "cut_no": 1}
        b = {"path": _solid(os.path.join(self.td, "b.jpg")), "query": "elevator shaft",
             "tags": "elevator, shaft", "scene": 12, "cut_no": 31}
        self.assertEqual(cu.pick_thumbnail_photo([b, a], title=TITLE, topic=TITLE), a["path"])
        small = {"path": _solid(os.path.join(self.td, "small.jpg"), 900, 506),
                 "query": "elevator shaft", "tags": "elevator, shaft", "scene": 0, "cut_no": 1}
        big = {"path": _solid(os.path.join(self.td, "big.jpg"), 1920, 1080),
               "query": "elevator shaft", "tags": "elevator, shaft", "scene": 1, "cut_no": 2}
        self.assertEqual(cu.pick_thumbnail_photo([small, big], title=TITLE, topic=TITLE), big["path"])

    def test_legacy_pick_background_untouched_for_other_modes(self):
        # 머니체크 등 다른 모드는 기존 pick_background 그대로 (함수 시그니처·동작 불변)
        wide = _solid(os.path.join(self.td, "wide.jpg"), 1920, 1080, 200)
        images = [{"path": wide, "source": "health", "title": "wide landscape"}]
        self.assertEqual(thumb_mod.pick_background(images, [{}]), wide)

    def test_server_uses_curiosity_picker_with_guards(self):
        srv = _read("서버.py")
        i = srv.index("건강창고 썸네일은 글자·배지가 구워 넣은 컷")
        block = srv[i:i + 4000]   # v2.3.54 — AI 설명 그림 썸네일 우선 블록이 앞에 추가됨
        self.assertIn("curiosity_mod.is_curiosity_preset(preset)", block)
        self.assertIn("curiosity_mod.pick_thumbnail_photo(", block)
        import re as _re
        self.assertTrue(_re.search(r"pick_thumbnail_photo\(\s*_raw,", block))
        self.assertIn("_pick_thumb_source(cand_thumb, None, settings=s, log=job.log)", block)
        self.assertIn('"tags": str(c.get("tags")', block)
        self.assertIn('"cut_no": int(c.get("cut_no") or 0)', block)


# ---------------------------------------------------------------- ④ 시골·자연 오매칭 차단
class SceneryOfftopicTest(unittest.TestCase):
    def test_words_added(self):
        for w in ("cabin", "barn", "shed", "meadow", "farm", "faucet", "countryside", "hut",
                  "rural", "field", "grass", "오두막", "헛간", "초원", "농장", "수도꼭지"):
            self.assertIn(w, cu.SCENERY_OFFTOPIC_WORDS)

    def test_penalty_excludes_scenery_candidates(self):
        q = "elevator shaft"
        for tags in ("cabin in the meadow", "red barn roof farm", "countryside road grass field",
                     "old hut in forest", "garden shed", "faucet tap water", "오두막 숲",
                     "초원 풀밭"):
            self.assertEqual(cu.penalty({"tags": tags}, q), 3, tags)
            self.assertTrue(cu.has_offtopic({"tags": tags}), tags)
        # 엘리베이터 사진은 그대로 0
        self.assertEqual(cu.penalty({"tags": "elevator shaft cables steel"}, q), 0)
        # 검색어가 직접 부른 낱말은 허용 (수도꼭지 주제 → water faucet)
        self.assertEqual(cu.penalty({"tags": "faucet tap water"}, "water faucet"), 0)

    def test_query_block(self):
        for q in ("countryside road", "cabin forest", "red barn roof", "green meadow", "farm field"):
            self.assertTrue(cu.is_blocked_query(q), q)
        # KO_EN '수도꼭지' 검색어는 살린다
        self.assertFalse(cu.is_blocked_query("water faucet"))
        self.assertFalse(cu.is_blocked_query("tap water"))
        self.assertFalse(cu.is_blocked_query("elevator shaft"))
        for _, ens in cu.KO_EN:
            for e in ens:
                self.assertFalse(cu.is_blocked_query(e), e)
        for q in cu.PHOTO_POOL + cu.VIDEO_POOL:
            self.assertFalse(cu.is_blocked_query(q), q)

    def test_health_cut_photo_skips_scenery_candidate(self):
        """_find_cut_photo: 시골 태그 후보는 건너뛰고 주제 사진을 고른다."""
        from engine import health as health_mod
        td = tempfile.mkdtemp(prefix="hm2351_fc_")
        self.addCleanup(shutil.rmtree, td, True)
        old_dl = health_mod.download_photo

        def fake_dl(url, dest):
            return _solid(dest, 1920, 1080, 190)

        cands = [
            {"id": "c1", "url": "https://pix.test/cabin.jpg", "title": "cabin meadow",
             "tags": "cabin, meadow, countryside, grass", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/1", "width": 1920, "height": 1080},
            {"id": "c2", "url": "https://pix.test/barn.jpg", "title": "red barn roof",
             "tags": "barn, farm, red, roof", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/2", "width": 1920, "height": 1080},
            {"id": "c3", "url": "https://pix.test/elev.jpg", "title": "elevator shaft cables",
             "tags": "elevator, shaft, cables, steel", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/3", "width": 1920, "height": 1080},
        ]
        health_mod.download_photo = fake_dl
        try:
            rec = health_mod._find_cut_photo(["elevator shaft"], {}, set(), td, "001_01", {},
                                             lambda q, s, limit=12, page=1: list(cands),
                                             match_query="elevator shaft", curio=cu)
        finally:
            health_mod.download_photo = old_dl
        self.assertTrue(rec, "주제 사진을 고르지 못했습니다")
        self.assertEqual(rec.get("id"), "c3")
        self.assertEqual(rec.get("tags"), "elevator, shaft, cables, steel")


# ---------------------------------------------------------------- ⑤ 재제작 원격 명령
class RemakeCommandTest(unittest.TestCase):
    def _payload(self, **kw):
        cmd = {"id": REMAKE_ID, "kind": "auto_batch", "approved": True,
               "channel_id": "algobomyeon", "channelId": "algobomyeon", "mode": "health",
               "preset": "curiosity", "topic": TITLE, "title": TITLE,
               "minutes": 9, "count": 1, "voiceEngine": "typecast",
               "publishMode": "youtube_unlisted", "shorts": True, "upload": True,
               "minVersion": "2.3.51",
               "note": "v2.3.51 고화질·썸네일 수리 후 1호 재제작 · 일부공개 · 기존 Vb1A6HAA-R4 유지"}
        cmd.update(kw)
        return json.dumps({"approved": True, "commands": [cmd]}, ensure_ascii=False)

    def test_remake_command_schema_and_build_request(self):
        cmds = rc.parse_payload(self._payload())
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["id"], REMAKE_ID)
        self.assertEqual(c["kind"], "auto_batch")
        self.assertTrue(c["approved"])
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertEqual(c["mode"], "health")
        self.assertEqual(c["preset"], "curiosity")
        self.assertEqual(c["minutes"], 9)
        self.assertEqual(c["count"], 1)
        self.assertEqual(c["voiceEngine"], "typecast")
        self.assertEqual(c["action"], "unlisted")
        self.assertTrue(c["shorts"])
        self.assertTrue(c["upload"])
        self.assertEqual(c["minVersion"], "2.3.51")
        self.assertEqual(c["topic"], TITLE)
        self.assertFalse(c["oneShot"])
        req = rc.build_request(c)
        self.assertEqual(req["mode"], "health")
        self.assertEqual(req["preset"], "curiosity")
        self.assertEqual(req["action"], "unlisted")
        self.assertTrue(req["upload"])
        self.assertTrue(req["shorts"])
        self.assertEqual(req["minutes"], 9)
        self.assertEqual(req["count"], 1)
        self.assertEqual(req["channelId"], "algobomyeon")
        self.assertEqual(req["input"], TITLE)
        self.assertEqual(req["voiceEngine"], "typecast")

    def test_min_version_gates_old_pc(self):
        self.assertFalse(rc.version_ok("2.3.51", "2.3.50"))
        self.assertTrue(rc.version_ok("2.3.51", "2.3.51"))
        self.assertTrue(rc.version_ok("2.3.51", version_mod.VERSION))


if __name__ == "__main__":
    unittest.main(verbosity=2)
