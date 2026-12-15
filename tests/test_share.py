# -*- coding: utf-8 -*-
"""v2.3.2 검수 배달(engine/share.py) 시험 — python -m unittest tests.test_share

성재님 요청: "히스토리 만든영상을 네가 볼수없나" → "그래" · "업데이트하고 네가 봐봐"
로이가 완성본을 직접 볼 수 있게 프레임·대본·보고서를 원드라이브 동기화 폴더와
GitHub cmd 브랜치(`sync/history_previews/`)로 자동 배달하는지 확인한다.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import share  # noqa: E402
from engine import util  # noqa: E402


def write(path, data=b"x"):
    util.ensure_dir(os.path.dirname(path))
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode) as f:
        f.write(data)


def make_mp4(path, size=2048):
    write(path, b"\x00\x00\x00\x18ftypmp42" + b"0" * size)


class FakeRunner(object):
    """ffmpeg 대신 — 출력 파일만 만들어 준다. 호출 횟수·인자를 기억한다."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = fail

    def __call__(self, args, timeout=None):
        self.calls.append(list(args))
        out = args[-1]
        if any(str(x) in str(out) for x in self.fail):
            return None
        write(out, b"\xff\xd8\xff\xe0" + b"0" * 128)
        return None


def make_output_folder(base, name="2026-12-14_0937_테스트 영상", with_video=True):
    folder = os.path.join(base, "영상", name)
    util.ensure_dir(folder)
    if with_video:
        make_mp4(os.path.join(folder, "본편.mp4"), 4096)
    make_mp4(os.path.join(folder, "쇼츠_예고편.mp4"), 1024)
    write(os.path.join(folder, "썸네일.png"), b"\x89PNG" + b"0" * 64)
    write(os.path.join(folder, "대본.md"), "# 1장면\n옛날 옛적에 사람들이 살았다.\n")
    write(os.path.join(folder, "유튜브_제목설명.txt"), "■ 추천 제목\n1. 테스트 제목\n")
    write(os.path.join(folder, "자막", "자막.srt"), "1\n00:00:00,000 --> 00:00:02,000\n안녕\n")
    util.write_json(os.path.join(folder, "메타.json"), {
        "title": "테스트 영상", "mode": "history", "duration": 600,
        "titles": ["테스트 영상", "두 번째 제목"], "tags": ["역사", "다큐"],
        "chapters": [{"time": "0:00", "label": "시작"}],
    })
    util.write_json(os.path.join(folder, "작업상태.json"), {
        "title": "테스트 영상", "scenes": [{"heading": "1", "text": "본문"}],
    })
    return folder


SETTINGS = {"shareVideo": True, "shareOneDrive": True, "shareGithub": False,
            "shareDriveApi": False, "githubToken": "", "mode": "history",
            "imageEngine": "free", "voiceEngine": "free", "voice": "ko-KR-InJoonNeural",
            "bgmVolume": 0.11, "sceneSec": 12, "storySubs": True, "shareKeep": 3}


class FramesPlanTest(unittest.TestCase):
    def test_zero_and_short(self):
        self.assertEqual(share.frames_plan(0), [])
        self.assertEqual(share.frames_plan(-5), [])
        self.assertEqual(share.frames_plan(1), [])

    def test_minimum_eight(self):
        self.assertEqual(len(share.frames_plan(20)), 8)

    def test_maximum_twelve(self):
        self.assertEqual(len(share.frames_plan(600)), 12)
        self.assertEqual(len(share.frames_plan(3600)), 12)

    def test_every_15_seconds_when_it_fits(self):
        plan = share.frames_plan(90)
        self.assertEqual(len(plan), 8)          # 90/15+1=7 → 최소 8장
        self.assertTrue(all(0 <= s < 90 for _, s in plan))

    def test_monotonic_and_inside_video(self):
        plan = share.frames_plan(300)
        secs = [s for _, s in plan]
        self.assertEqual(secs, sorted(secs))
        self.assertTrue(secs[-1] <= 300)
        self.assertEqual([n for n, _ in plan], list(range(1, len(plan) + 1)))

    def test_label(self):
        self.assertEqual(share.ts_label(0), "0:00")
        self.assertEqual(share.ts_label(65.4), "1:05")
        self.assertEqual(share.ts_label("bad"), "0:00")

    def test_frame_name(self):
        self.assertEqual(share.frame_name(3), "frame_03.jpg")
        self.assertEqual(share.frame_name(12), "frame_12.jpg")


class FrameCommandTest(unittest.TestCase):
    def test_frame_args(self):
        args = share.frame_args("ffmpeg.exe", "본편.mp4", 12.345, "out.jpg")
        self.assertEqual(args[0], "ffmpeg.exe")
        self.assertIn("-ss", args)
        self.assertEqual(args[args.index("-ss") + 1], "12.35")
        self.assertEqual(args[args.index("-frames:v") + 1], "1")
        self.assertIn("scale=1280:-2", args)
        self.assertEqual(args[-1], "out.jpg")

    def test_sheet_args_grid(self):
        args = share.sheet_args("ffmpeg", "frames/frame_%02d.jpg", "sheet.jpg", 12)
        self.assertIn("-start_number", args)
        self.assertTrue(any("tile=4x3" in a for a in args))
        args9 = share.sheet_args("ffmpeg", "p", "s.jpg", 9)
        self.assertTrue(any("tile=4x3" in a for a in args9))     # 9장 → 4열 3행
        args3 = share.sheet_args("ffmpeg", "p", "s.jpg", 3)
        self.assertTrue(any("tile=3x1" in a for a in args3))


class ExtractFramesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_extracts_frames_and_sheet(self):
        video = os.path.join(self.tmp, "본편.mp4")
        make_mp4(video)
        runner = FakeRunner()
        got = share.extract_frames(video, os.path.join(self.tmp, "w"), dur=300,
                                   runner=runner, ffmpeg="ffmpeg")
        self.assertTrue(got["ok"])
        self.assertEqual(len(got["frames"]), 12)
        self.assertEqual(got["sheet"], share.SHEET)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "w", "frame_01.jpg")))
        # 12장 + 콘택트시트 1
        self.assertEqual(len(runner.calls), 13)

    def test_missing_video(self):
        got = share.extract_frames(os.path.join(self.tmp, "없음.mp4"), self.tmp,
                                   dur=300, runner=FakeRunner(), ffmpeg="ffmpeg")
        self.assertFalse(got["ok"])
        self.assertTrue(got["error"])

    def test_no_duration(self):
        video = os.path.join(self.tmp, "v.mp4")
        make_mp4(video)
        got = share.extract_frames(video, self.tmp, dur=0, runner=FakeRunner(),
                                   ffmpeg="ffmpeg", every=15)
        self.assertFalse(got["ok"])          # 길이를 모르면 프레임을 잡지 않는다

    def test_sheet_failure_keeps_frames(self):
        video = os.path.join(self.tmp, "v.mp4")
        make_mp4(video)
        runner = FakeRunner(fail=(share.SHEET,))
        got = share.extract_frames(video, self.tmp, dur=120, runner=runner, ffmpeg="ffmpeg")
        self.assertTrue(got["ok"])
        self.assertEqual(got["sheet"], "")


class SyncRootsTest(unittest.TestCase):
    def test_onedrive_env(self):
        roots = share.sync_roots(env={"OneDrive": r"C:\Users\a\OneDrive"},
                                 isdir=lambda p: p == r"C:\Users\a\OneDrive")
        self.assertEqual(len(roots), 1)
        self.assertEqual(roots[0]["kind"], "onedrive")
        self.assertIn("OneDrive", roots[0]["root"])

    def test_commercial_and_consumer(self):
        env = {"OneDriveConsumer": r"C:\u\OneDrive",
               "OneDriveCommercial": r"C:\u\OneDrive - 회사",
               "USERPROFILE": r"C:\없는사용자"}
        theirs = {env["OneDriveConsumer"], env["OneDriveCommercial"]}
        roots = share.sync_roots(env=env, isdir=lambda p: p in theirs)
        self.assertEqual(len(roots), 2)
        self.assertTrue(all(r["kind"] == "onedrive" for r in roots))

    def test_userprofile_onedrive(self):
        roots = share.sync_roots(env={"USERPROFILE": r"C:\Users\a"},
                                 isdir=lambda p: p.lower().endswith("onedrive"),
                                 listdir=lambda p: [])
        self.assertEqual(len(roots), 1)
        self.assertTrue(roots[0]["root"].endswith("OneDrive"))

    def test_google_drive_desktop(self):
        roots = share.sync_roots(env={"USERPROFILE": r"C:\Users\a"},
                                 isdir=lambda p: p == r"G:\내 드라이브",
                                 listdir=lambda p: [])
        self.assertEqual(len(roots), 1)
        self.assertEqual(roots[0]["kind"], "gdrive")
        self.assertEqual(roots[0]["root"], r"G:\내 드라이브")

    def test_nothing_found(self):
        self.assertEqual(share.sync_roots(env={}, isdir=lambda p: False, listdir=lambda p: []), [])

    def test_dedupe(self):
        roots = share.sync_roots(env={"OneDrive": r"C:\u\OneDrive",
                                      "OneDriveConsumer": r"C:\u\OneDrive"},
                                 isdir=lambda p: p == r"C:\u\OneDrive")
        self.assertEqual(len(roots), 1)

    def test_onedrive_with_company_suffix(self):
        roots = share.sync_roots(env={"USERPROFILE": r"C:\Users\a"},
                                 isdir=lambda p: str(p).replace("/", "\\") ==
                                     r"C:\Users\a\OneDrive - 두레상사",
                                 listdir=lambda p: ["OneDrive - 두레상사", "문서"])
        self.assertEqual(len(roots), 1)
        self.assertTrue(roots[0]["root"].endswith("OneDrive - 두레상사"))
        self.assertEqual(roots[0]["kind"], "onedrive")


class IdTest(unittest.TestCase):
    def test_safe_id_strips_bad_chars(self):
        pid = share.safe_id("20261214-0937", "제목/나쁜:글자*들?")
        self.assertNotIn("/", pid)
        self.assertNotIn(":", pid)
        self.assertTrue(pid.startswith("20261214-0937_"))

    def test_slug_is_ascii(self):
        s = share.slug("2026-12-14 09:37:00", "제목")
        self.assertTrue(s.isascii())
        self.assertNotIn(" ", s)
        self.assertEqual(s, share.slug("2026-12-14 09:37:00", "제목"))

    def test_package_dir(self):
        p = share.package_dir(r"C:\OneDrive", "20261214-0937_제목")
        self.assertIn(share.MARK_DIR, p)
        self.assertTrue(p.endswith("20261214-0937_제목"))


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.folder = make_output_folder(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_from_result(self):
        rep = share.build_report(result={"title": "제목", "folder": self.folder, "duration": 600,
                                         "scenes": 20, "chars": 5000, "mode": "history",
                                         "upload": {"status": "done", "url": "https://youtu.be/x",
                                                    "privacy": "unlisted"}},
                                 logs=["10:00  완성: 본편.mp4", "10:00  썸네일 생성 실패"],
                                 settings=SETTINGS)
        self.assertEqual(rep["title"], "제목")
        self.assertEqual(rep["duration"], 600)
        self.assertEqual(rep["durationLabel"], "10:00")
        self.assertEqual(rep["youtubeUrl"], "https://youtu.be/x")
        self.assertEqual(len(rep["warnings"]), 1)
        self.assertIn("썸네일", rep["warnings"][0])
        self.assertEqual(rep["modeLabel"], "역사 다큐 (밝은 현대 다큐 일러스트)")

    def test_from_folder_backfill(self):
        rep = share.build_report(folder=self.folder, settings=SETTINGS,
                                 probe=lambda p: 0)
        self.assertEqual(rep["title"], "테스트 영상")
        self.assertEqual(rep["duration"], 600)          # 메타.json 에서
        self.assertEqual(rep["scenes"], 1)              # 작업상태.json 에서
        self.assertIn("옛날", rep["script"])            # 대본.md 에서
        self.assertEqual(rep["thumbnail"], "썸네일.png")

    def test_settings_snapshot_has_no_secrets(self):
        rep = share.build_report(folder=self.folder, settings=dict(
            SETTINGS, paidGeminiKey="AIzaSECRET", elevenKey="sk_SECRET",
            geminiKeys=["AIzaSECRET"], hfToken="hf_SECRET"))
        blob = json.dumps(rep, ensure_ascii=False)
        self.assertNotIn("SECRET", blob)
        self.assertTrue(rep["settings"]["paidImage"])
        self.assertTrue(rep["settings"]["hf"])

    def test_markdown_summary(self):
        rep = share.build_report(result={"title": "제목", "folder": self.folder,
                                         "duration": 300, "scenes": 5, "chars": 1200},
                                 logs=["경고: 그림 대체"], settings=SETTINGS)
        md = share.report_markdown(dict(rep, frames=[{"file": "frame_01.jpg", "label": "0:12"}]))
        self.assertIn("# 🎬 제목", md)
        self.assertIn("5:00", md)
        self.assertIn("경고", md)
        self.assertIn("frame_01.jpg", md)

    def test_id_is_folder_based(self):
        a = share.build_report(folder=self.folder, settings=SETTINGS)
        b = share.build_report(folder=self.folder, settings=SETTINGS)
        self.assertEqual(a["id"], b["id"])              # 다시 보내도 같은 자리

    def test_pick_video_ignores_shorts(self):
        self.assertTrue(share._pick_from_folder(self.folder).endswith("본편.mp4"))


class CollectFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.folder = make_output_folder(self.tmp)
        self.work = os.path.join(self.tmp, "work")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_package_contents(self):
        rep = share.build_report(folder=self.folder, settings=SETTINGS)
        files = share.collect_files(rep, self.folder, self.work, runner=FakeRunner(),
                                    with_movie=True)
        self.assertIn(share.REPORT_JSON, files)
        self.assertIn(share.REPORT_MD, files)
        self.assertIn(share.SCRIPT_TXT, files)
        self.assertIn(share.SUB_SRT, files)
        self.assertIn(share.THUMB, files)
        self.assertIn("frames/frame_01.jpg", files)
        self.assertIn(share.SHEET, files)
        self.assertTrue(any(k.startswith("__movie__") for k in files))
        body = json.loads(files[share.REPORT_JSON].decode("utf-8"))
        self.assertTrue(body["frames"])

    def test_movie_can_be_excluded(self):
        rep = share.build_report(folder=self.folder, settings=SETTINGS)
        files = share.collect_files(rep, self.folder, self.work, runner=FakeRunner(),
                                    with_movie=False)
        self.assertFalse(any(k.startswith("__movie__") for k in files))

    def test_big_movie_skipped(self):
        old = share.MAX_MOVIE_MB
        share.MAX_MOVIE_MB = 0.0001
        try:
            rep = share.build_report(folder=self.folder, settings=SETTINGS)
            files = share.collect_files(rep, self.folder, self.work, runner=FakeRunner())
            self.assertFalse(any(k.startswith("__movie__") for k in files))
        finally:
            share.MAX_MOVIE_MB = old

    def test_reuses_previous_frames(self):
        rep = share.build_report(folder=self.folder, settings=SETTINGS)
        files = share.collect_files(rep, self.folder, self.work, runner=FakeRunner())
        pkg = os.path.join(self.tmp, "pkg")
        for name, data in files.items():
            if name.startswith("__movie__"):
                continue
            write(os.path.join(pkg, name), data)
        runner = FakeRunner()
        rep2 = share.build_report(folder=self.folder, settings=SETTINGS)
        files2 = share.collect_files(rep2, self.folder, os.path.join(self.tmp, "work2"),
                                     runner=runner, prev_dir=pkg)
        self.assertEqual(runner.calls, [])              # 다시 인코딩하지 않는다
        self.assertTrue(files2["frames/frame_01.jpg"])
        self.assertEqual(len(rep2["frames"]), len(rep["frames"]))


class DeliverSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "OneDrive")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_writes_package(self):
        rep = {"id": "20261214-0937_제목", "title": "제목", "created": "2026-12-14 09:37:00"}
        files = {"a.json": b"{}", "frames/frame_01.jpg": b"jpg"}
        got = share.deliver_sync(rep, files, [{"root": self.root, "label": "원드라이브"}], keep=3)
        self.assertTrue(got["ok"])
        dest = os.path.join(self.root, share.MARK_DIR, "20261214-0937_제목")
        self.assertTrue(os.path.isfile(os.path.join(dest, "a.json")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "frames", "frame_01.jpg")))

    def test_movie_key_written_without_prefix(self):
        rep = {"id": "a"}
        got = share.deliver_sync(rep, {"__movie__" + share.SHORTS_MP4: b"mp4"},
                                 [{"root": self.root}])
        self.assertTrue(got["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, share.MARK_DIR, "a",
                                                    share.SHORTS_MP4)))

    def test_no_roots(self):
        got = share.deliver_sync({"id": "a"}, {"a": b""}, [])
        self.assertFalse(got["ok"])
        self.assertTrue(got["error"])

    def test_prune_keeps_newest(self):
        for i in range(5):
            pid = "2026121%d-0000_편" % i
            dest = os.path.join(self.root, share.MARK_DIR, pid)
            write(os.path.join(dest, share.REPORT_JSON), b"{}")
            write(os.path.join(dest, "x.json"), b"{}")
        share.prune_sync([{"root": self.root}], keep=2)
        left = sorted(os.listdir(os.path.join(self.root, share.MARK_DIR)))
        self.assertEqual(left, ["20261213-0000_편", "20261214-0000_편"])

    def test_prune_ignores_foreign_folders(self):
        foreign = os.path.join(self.root, share.MARK_DIR, "내가_직접_만든_폴더")
        write(os.path.join(foreign, "중요.txt"), b"keep me")
        share.prune_sync([{"root": self.root}], keep=1)
        self.assertTrue(os.path.isfile(os.path.join(foreign, "중요.txt")))


def fake_http(responses):
    """(url 조각, 상태, 본문[, 메서드]) 규칙을 순서대로 맞춰 주는 가짜 통신."""
    calls = []

    def _http(method, url, headers, data=None, timeout=None):
        calls.append({"method": method, "url": url, "headers": headers, "data": data})
        for rule in responses:
            key, status, body = rule[0], rule[1], rule[2]
            method_want = rule[3] if len(rule) > 3 else None
            if key in url and (method_want is None or method_want == method):
                return status, body
        return 404, {"message": "not found"}

    _http.calls = calls
    return _http


class GithubPushTest(unittest.TestCase):
    def cfg(self, token="ghp_test"):
        return {"token": token, "repo": "lsj1266/history-maker", "branch": "cmd", "enabled": True}

    def base_rules(self):
        api = share.GH_API + "/repos/lsj1266/history-maker"
        return [
            ("/git/ref/heads/cmd", 200, {"object": {"sha": "head1"}}, "GET"),
            ("/git/commits/head1", 200, {"tree": {"sha": "tree1"}}, "GET"),
            ("/git/blobs", 201, {"sha": "blobX"}, "POST"),
            ("/git/trees", 201, {"sha": "tree2"}, "POST"),
            ("/git/commits", 201, {"sha": "commit2"}, "POST"),
            ("/git/refs/heads/cmd", 200, {"object": {"sha": "commit2"}}, "PATCH"),
        ]

    def test_no_token(self):
        out = share.push_github([("a/b.json", b"{}")], self.cfg(token=""))
        self.assertFalse(out["ok"])
        self.assertIn("토큰", out["error"])

    def test_happy_path(self):
        http = fake_http(self.base_rules())
        out = share.push_github([("sync/history_previews/x/index.json", b'{"a":1}')],
                                self.cfg(), message="검수", http=http)
        self.assertTrue(out["ok"])
        self.assertEqual(out["commit"], "commit2")
        kinds = [(c["method"], c["url"].split("api.github.com")[1]) for c in http.calls]
        self.assertEqual(kinds[0][0], "GET")
        self.assertTrue(any(m == "POST" and u.endswith("/git/blobs") for m, u in kinds))
        self.assertTrue(any(m == "PATCH" and u.endswith("/git/refs/heads/cmd") for m, u in kinds))
        blob = [c for c in http.calls if c["url"].endswith("/git/blobs")][0]
        body = json.loads(blob["data"].decode("utf-8"))
        self.assertEqual(body["encoding"], "base64")
        import base64
        self.assertEqual(base64.b64decode(body["content"]), b'{"a":1}')

    def test_branch_missing_creates_from_default(self):
        rules = [
            ("/git/ref/heads/main", 200, {"object": {"sha": "main1"}}, "GET"),
            ("/git/commits/main1", 200, {"tree": {"sha": "tree1"}}, "GET"),
            ("/git/ref/heads/cmd", 404, {"message": "Not Found"}, "GET"),
            ("/git/refs/heads/cmd", 200, {"object": {"sha": "commit2"}}, "PATCH"),
            ("/git/refs", 201, {"ref": "refs/heads/cmd"}, "POST"),
            ("/git/blobs", 201, {"sha": "blobX"}, "POST"),
            ("/git/trees", 201, {"sha": "tree2"}, "POST"),
            ("/git/commits", 201, {"sha": "commit2"}, "POST"),
            ("/repos/lsj1266/history-maker", 200, {"default_branch": "main"}, "GET"),
        ]
        http = fake_http(rules)
        out = share.push_github([("a.json", b"{}")], self.cfg(), http=http)
        self.assertTrue(out["ok"], out)
        self.assertTrue(any(c["url"].endswith("/git/refs") and c["method"] == "POST"
                            for c in http.calls))

    def test_blob_failure(self):
        rules = [r for r in self.base_rules() if "/git/blobs" not in r[0]]
        http = fake_http(rules)
        out = share.push_github([("a.json", b"{}")], self.cfg(), http=http)
        self.assertFalse(out["ok"])
        self.assertIn("blob", out["error"])

    def test_empty_files(self):
        out = share.push_github([], self.cfg())
        self.assertFalse(out["ok"])

    def test_gh_files_excludes_movie_and_big(self):
        old = share.MAX_GH_BYTES
        share.MAX_GH_BYTES = 10
        try:
            rep = {"id": "20261214-0937_제목", "title": "제목"}
            files = {"검수보고.json": b"12345", "__movie__x.mp4": b"1", "big.json": b"1" * 50}
            got, folder = share.gh_files(rep, files)
        finally:
            share.MAX_GH_BYTES = old
        names = [p for p, _ in got]
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].endswith("검수보고.json"))
        self.assertTrue(folder.startswith(share.GH_PREFIX + "/"))
        self.assertTrue(folder.isascii())
        # 같은 편은 같은 폴더로
        _, folder2 = share.gh_files(rep, files)
        self.assertEqual(folder, folder2)

    def test_publish_index(self):
        state = {"videos": [{"id": "a", "title": "제목", "at": "2026-12-14",
                             "youtubeUrl": "https://youtu.be/x", "folder": "f"}]}
        files = share.publish_index(state)
        self.assertEqual(files[0][0], "sync/history_previews/index.json")
        body = json.loads(files[0][1].decode("utf-8"))
        self.assertEqual(body["videos"][0]["title"], "제목")
        self.assertNotIn("folder_path_secret", json.dumps(body))

    def test_raw_urls(self):
        self.assertEqual(
            share.raw_url("", "index.json"),
            "https://raw.githubusercontent.com/lsj1266/history-maker/cmd/sync/history_previews/index.json")
        u = share.raw_url("sync/history_previews/x", "검수보고.json")
        self.assertIn("sync/history_previews/x/", u)
        self.assertTrue(u.isascii())          # 한글 경로도 퍼센트 인코딩
        self.assertIn("%EA%B2%80", u)


class DriveTest(unittest.TestCase):
    def test_folder_query(self):
        q = share.drive_folder_query("히스토리메이커_완성영상")
        self.assertIn("application/vnd.google-apps.folder", q)
        self.assertIn("히스토리메이커_완성영상", q)
        self.assertIn("trashed=false", q)

    def test_query_escapes_quote(self):
        self.assertIn("\\'", share.drive_folder_query("a'b"))

    def test_no_token_file(self):
        tmp = tempfile.mkdtemp()
        try:
            cfg = share.drive_cfg({}, base=tmp)
            self.assertFalse(cfg["enabled"])
            out = share.upload_drive({"a": b""}, cfg)
            self.assertFalse(out["ok"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_uploads_into_folder(self):
        calls = []

        def http(method, url, headers, data=None, timeout=None):
            calls.append((method, url))
            if "/drive/v3/files?q=" in url:
                return 200, {"files": [{"id": "folder123"}]}
            if "upload/drive/v3" in url:
                return 200, {"id": "file1"}
            return 404, {}

        cfg = {"enabled": True, "token": "ya29", "folder": share.MARK_DIR}
        out = share.upload_drive({"a.json": b"{}", "__movie__b.mp4": b"1"}, cfg, http=http)
        self.assertTrue(out["ok"])
        self.assertEqual(out["folderId"], "folder123")
        self.assertEqual(len([c for c in calls if "upload/drive/v3" in c[1]]), 1)   # mp4 제외


class StateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_push_dedupes_by_id(self):
        state = share.state_push({}, {"id": "a", "title": "1"})
        state = share.state_push(state, {"id": "b", "title": "2"})
        state = share.state_push(state, {"id": "a", "title": "1-고침"})
        self.assertEqual([v["id"] for v in state["videos"]], ["a", "b"])
        self.assertEqual(state["videos"][0]["title"], "1-고침")

    def test_cap(self):
        state = {}
        for i in range(share.STATE_MAX + 5):
            state = share.state_push(state, {"id": str(i)})
        state = share.save_state(state, base=self.tmp)
        self.assertEqual(len(state["videos"]), share.STATE_MAX)
        self.assertEqual(share.load_state(base=self.tmp)["videos"][0]["id"],
                         str(share.STATE_MAX + 4))

    def test_broken_file(self):
        write(os.path.join(self.tmp, share.STATE_FILE), b"{not json")
        self.assertEqual(share.load_state(base=self.tmp)["videos"], [])


class FinishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.base = os.path.join(self.tmp, "prog")
        self.root = os.path.join(self.tmp, "OneDrive")
        self.folder = make_output_folder(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_end_to_end_onedrive(self):
        res = share.finish(folder=self.folder, settings=SETTINGS, base=self.base,
                           roots=[{"root": self.root, "label": "원드라이브"}],
                           runner=FakeRunner())
        self.assertTrue(res["ok"], res)
        self.assertIn("원드라이브 ✓", res["summary"])
        pid = share.build_report(folder=self.folder, settings=SETTINGS)["id"]
        dest = os.path.join(self.root, share.MARK_DIR, pid)
        self.assertTrue(os.path.isfile(os.path.join(dest, share.REPORT_JSON)))
        self.assertTrue(os.path.isfile(os.path.join(dest, share.REPORT_MD)))
        self.assertTrue(os.path.isdir(os.path.join(dest, "frames")))
        # 이 PC 보관본 + 기록
        self.assertTrue(os.path.isdir(os.path.join(self.folder, "검수", "패키지")))
        state = share.load_state(base=self.base)
        self.assertEqual(len(state["videos"]), 1)
        self.assertTrue(state["videos"][0]["onedrive"])

    def test_twice_same_place(self):
        share.finish(folder=self.folder, settings=SETTINGS, base=self.base,
                     roots=[{"root": self.root}], runner=FakeRunner())
        share.finish(folder=self.folder, settings=SETTINGS, base=self.base,
                     roots=[{"root": self.root}], runner=FakeRunner())
        state = share.load_state(base=self.base)
        self.assertEqual(len(state["videos"]), 1)
        items = os.listdir(os.path.join(self.root, share.MARK_DIR))
        self.assertEqual(len(items), 1)

    def test_upload_url_written(self):
        res = share.finish(folder=self.folder, upload={"status": "done", "url": "https://youtu.be/abc",
                                                       "privacy": "unlisted"},
                           settings=SETTINGS, base=self.base,
                           roots=[{"root": self.root}], runner=FakeRunner())
        self.assertTrue(res["ok"])
        pid = share.build_report(folder=self.folder, settings=SETTINGS)["id"]
        body = util.read_json(os.path.join(self.root, share.MARK_DIR, pid,
                                           share.REPORT_JSON), {})
        self.assertEqual(body["youtubeUrl"], "https://youtu.be/abc")
        self.assertEqual(body["upload"]["privacy"], "unlisted")

    def test_off_switch(self):
        res = share.finish(folder=self.folder, settings=dict(SETTINGS, shareVideo=False),
                           base=self.base, roots=[{"root": self.root}])
        self.assertFalse(res["ok"])
        self.assertTrue(res["skipped"])
        self.assertFalse(os.path.isdir(os.path.join(self.root, share.MARK_DIR)))

    def test_no_roots_no_crash(self):
        res = share.finish(folder=self.folder, settings=SETTINGS, base=self.base, roots=[],
                           runner=FakeRunner())
        self.assertFalse(res["ok"])                   # 보낼 곳은 없지만 예외는 없다
        self.assertIn("원드라이브 ✗", res["summary"])
        self.assertTrue(os.path.isdir(os.path.join(self.folder, "검수", "패키지")))

    def test_broken_folder(self):
        res = share.finish(folder=os.path.join(self.tmp, "없는폴더"), settings=SETTINGS,
                           base=self.base, roots=[{"root": self.root}], runner=FakeRunner())
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("error") or res.get("skipped"))

    def test_github_on_with_fake_http(self):
        http = fake_http(GithubPushTest().base_rules())
        st = dict(SETTINGS, shareGithub=True, githubToken="ghp_x")
        res = share.finish(folder=self.folder, settings=st, base=self.base,
                           roots=[], runner=FakeRunner(), http=http)
        self.assertTrue(res["github"]["ok"], res["github"])
        self.assertTrue(res["github"]["report"].startswith("https://raw.githubusercontent.com"))
        state = share.load_state(base=self.base)
        self.assertTrue(state["videos"][0]["github"])

    def test_summary_line(self):
        self.assertIn("원드라이브 ✓", share.summary_line({"onedrive": {"ok": True}}))
        self.assertIn("깃허브 ✗", share.summary_line({"github": {"error": "토큰"}}))
        self.assertTrue(share.summary_line({}))


class BackfillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "영상")
        self.base = os.path.join(self.tmp, "prog")
        self.sent = os.path.join(self.tmp, "OneDrive")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, name, sub=""):
        folder = make_output_folder(os.path.join(self.tmp, name), name)
        if sub:
            folder = os.path.join(self.tmp, "영상", sub, name)
            util.ensure_dir(folder)
            make_mp4(os.path.join(folder, "본편.mp4"))
            write(os.path.join(folder, "메타.json"), json.dumps({"title": name}))
            write(os.path.join(folder, "썸네일.png"), b"png")
        return folder

    def test_picks_newest_three(self):
        for name in ("2026-12-14_0800_a", "2026-12-14_0900_b", "2026-12-14_1000_c",
                     "2026-12-13_0900_d"):
            make_output_folder(self.tmp, name)
        got = share.backfill_targets(root=self.root, limit=3)
        self.assertEqual(len(got), 3)
        self.assertTrue(os.path.basename(got[0]).startswith("2026-12-14_1000"))

    def test_skips_already_sent(self):
        folder = make_output_folder(self.tmp, "2026-12-14_1000_x")
        write(os.path.join(folder, "검수", "패키지", "검수보고.json"), b"{}")
        self.assertEqual(share.backfill_targets(root=self.root, limit=3), [])

    def test_skips_incomplete(self):
        folder = os.path.join(self.root, "2026-12-14_1000_빈폴더")
        util.ensure_dir(folder)
        write(os.path.join(folder, "메타.json"), b"{}")     # 영상 없음
        self.assertEqual(share.backfill_targets(root=self.root), [])

    def test_recurses_mode_folder(self):
        sub = os.path.join(self.root, "스틱맨", "2026-12-14_1100_스틱맨편")
        util.ensure_dir(sub)
        make_mp4(os.path.join(sub, "본편.mp4"))
        write(os.path.join(sub, "메타.json"), json.dumps({"title": "스틱맨편"}))
        got = share.backfill_targets(root=self.root)
        self.assertEqual(len(got), 1)

    def test_backfill_once_per_version(self):
        make_output_folder(self.tmp, "2026-12-14_1000_a")
        r1 = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                            roots=[{"root": self.sent}], limit=3, root=self.root)
        self.assertTrue(r1["ok"], r1)
        self.assertEqual(len(r1["sent"]), 1)
        r2 = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                            roots=[{"root": self.sent}], limit=3, root=self.root)
        self.assertTrue(r2["skipped"])


    def test_failed_delivery_retries_next_start(self):
        """보낼 곳이 없어 실패하면 다음 시작에 다시 시도한다(최대 3번)."""
        make_output_folder(self.tmp, "2026-12-14_1000_a")
        r1 = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                            roots=[], limit=3, root=self.root)
        self.assertFalse(r1["ok"])
        done = util.read_json(os.path.join(self.base, share.DONE_FILE), {})
        self.assertTrue(done.get("failed"))
        r2 = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                            roots=[{"root": self.sent}], limit=3, root=self.root)
        self.assertFalse(r2.get("skipped"))          # 건너뛰지 않고 다시 보낸다
        self.assertTrue(r2["ok"], r2)
        done = util.read_json(os.path.join(self.base, share.DONE_FILE), {})
        self.assertFalse(done.get("failed"))
        r3 = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                            roots=[{"root": self.sent}], limit=3, root=self.root)
        self.assertTrue(r3["skipped"])

    def test_retry_gives_up_after_three(self):
        make_output_folder(self.tmp, "2026-12-14_1000_a")
        for i in range(4):
            share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                           roots=[], limit=3, root=self.root)
        r = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                           roots=[], limit=3, root=self.root)
        self.assertTrue(r["skipped"])

    def test_force_resends(self):
        folder = make_output_folder(self.tmp, "2026-12-14_1000_a")
        write(os.path.join(folder, "검수", "패키지", "검수보고.json"), b"{}")
        r = share.backfill(settings=SETTINGS, base=self.base, runner=FakeRunner(),
                           roots=[{"root": self.sent}], limit=3, force=True, root=self.root)
        self.assertTrue(r["ok"], r)


class StatusTest(unittest.TestCase):
    def test_status_shape(self):
        st = share.status(dict(SETTINGS, githubToken="ghp_abcdefghijklmn", shareGithub=True),
                          roots=[{"root": r"C:\u\OneDrive", "label": "원드라이브"}])
        self.assertTrue(st["on"])
        self.assertEqual(len(st["onedrive"]["roots"]), 1)
        self.assertTrue(st["github"]["on"])
        self.assertNotIn("ghp_abcdefghijklmn", json.dumps(st))     # 토큰은 가린다
        self.assertTrue(st["github"]["index"].endswith("index.json"))

    def test_github_off_without_token(self):
        st = share.status(SETTINGS, roots=[])
        self.assertFalse(st["github"]["on"])


if __name__ == "__main__":
    unittest.main()
