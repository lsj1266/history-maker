# -*- coding: utf-8 -*-
"""바탕화면 바로가기 테스트 — Windows 없이 경로 선택·PowerShell 스크립트·플래그를 검증한다."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import icon  # noqa: E402
from engine import shortcut  # noqa: E402
from engine import util  # noqa: E402


class PathTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _dir(self, *parts):
        p = os.path.join(self.td, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    def test_preferred_home(self):
        self.assertEqual(shortcut.preferred_home({"SystemDrive": "C:"}), "C:\\히스토리메이커")
        self.assertEqual(shortcut.preferred_home({"SystemDrive": "D:"}), "D:\\히스토리메이커")
        self.assertEqual(shortcut.preferred_home({"SystemDrive": "c:\\"}), "c:\\히스토리메이커")
        self.assertEqual(shortcut.preferred_home({}), "C:\\히스토리메이커")

    def test_bat_prefers_c_drive_folder(self):
        cands = shortcut.bat_candidates({"SystemDrive": "C:"}, base="C:\\어딘가")
        self.assertEqual(cands[0], "C:\\히스토리메이커\\히스토리메이커_실행.bat")
        self.assertEqual(cands[1], "C:\\어딘가\\히스토리메이커_실행.bat")

    def test_resolve_bat_prefers_home_when_present(self):
        home = self._dir("히스토리메이커")
        bat = os.path.join(home, shortcut.BAT_NAME)
        open(bat, "w", encoding="utf-8").close()
        base = os.path.join(self.td, "프로그램")
        os.makedirs(base)
        self.assertEqual(shortcut.resolve_bat(base=base, home_dir=home), bat)
        self.assertEqual(shortcut.resolve_bat(base=base, home_dir=self._dir("없는집")),
                         os.path.join(base, shortcut.BAT_NAME))

    def test_desktop_userprofile_and_onedrive(self):
        desk = self._dir("user", "Desktop")
        od = self._dir("onedrive", "Desktop")
        env = {"USERPROFILE": os.path.join(self.td, "user"),
               "OneDrive": os.path.join(self.td, "onedrive")}
        self.assertEqual(shortcut.desktop_dirs(env=env), [desk, od])

    def test_desktop_missing_and_duplicate(self):
        desk = self._dir("user", "Desktop")
        env = {"USERPROFILE": os.path.join(self.td, "user"),
               "OneDrive": os.path.join(self.td, "없는원드라이브"),
               "OneDriveConsumer": os.path.join(self.td, "user")}
        # OneDriveConsumer = USERPROFILE 이면 Desktop 한 곳으로 합쳐진다
        self.assertEqual(shortcut.desktop_dirs(env=env), [desk])
        self.assertEqual(shortcut.desktop_dirs(env={}), [])

    def test_missing_and_existing_lnks(self):
        desk = self._dir("user", "Desktop")
        od = self._dir("onedrive", "Desktop")
        env = {"USERPROFILE": os.path.join(self.td, "user"),
               "OneDrive": os.path.join(self.td, "onedrive")}
        open(os.path.join(od, shortcut.LNK_NAME), "w").close()
        self.assertEqual(shortcut.existing_lnks(env=env), [os.path.join(od, shortcut.LNK_NAME)])
        self.assertEqual(shortcut.missing_lnks(env=env), [os.path.join(desk, shortcut.LNK_NAME)])


class ScriptTest(unittest.TestCase):
    def test_ps1_points_at_bat_and_desktop(self):
        s = shortcut.build_ps1("C:\\Users\\김\\Desktop\\히스토리메이커.lnk",
                               "C:\\히스토리메이커\\히스토리메이커_실행.bat",
                               "C:\\히스토리메이커")
        self.assertIn("New-Object -ComObject WScript.Shell", s)
        # Windows 11 작업표시줄 고정을 위해 cmd.exe를 거친다
        self.assertIn('$sc.TargetPath = "$env:SystemRoot\\System32\\cmd.exe"', s)
        self.assertIn("$sc.Arguments = '/c \"C:\\히스토리메이커\\히스토리메이커_실행.bat\"'", s)
        self.assertIn("$sc.WorkingDirectory = 'C:\\히스토리메이커'", s)
        self.assertIn("CreateShortcut('C:\\Users\\김\\Desktop\\히스토리메이커.lnk')", s)
        self.assertIn("$sc.Save()", s)

    def test_ps1_escapes_single_quote(self):
        s = shortcut.build_ps1("D:\\O'Brien\\Desktop\\히스토리메이커.lnk", "D:\\O'Brien\\run.bat")
        self.assertIn("'D:\\O''Brien\\Desktop\\히스토리메이커.lnk'", s)
        self.assertIn("'/c \"D:\\O''Brien\\run.bat\"'", s)

    def test_ps1_workdir_defaults_to_bat_folder(self):
        s = shortcut.build_ps1("C:\\d\\x.lnk", "C:\\히스토리메이커\\히스토리메이커_실행.bat")
        self.assertIn("$sc.WorkingDirectory = 'C:\\히스토리메이커'", s)

    def test_module_bat_exists_in_project(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, shortcut.BAT_NAME)))


class EnsureTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.user = os.path.join(self.td, "user")
        self.desk = os.path.join(self.user, "Desktop")
        os.makedirs(self.desk)
        self.od = os.path.join(self.td, "onedrive")
        os.makedirs(os.path.join(self.od, "Desktop"))
        self.env = {"USERPROFILE": self.user, "OneDrive": self.od}
        self.settings = os.path.join(self.td, "설정.json")
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump({"autoUpdate": False, "shortcutIconVersion": icon.ICON_VERSION}, f)
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _runner(self, code=0):
        def run(script, timeout=None):
            self.calls.append(script)
            return code, "ok"
        return run

    def _flag(self):
        with open(self.settings, encoding="utf-8") as f:
            return json.load(f)

    def test_non_windows_is_noop(self):
        def boom(*a, **k):
            raise AssertionError("Windows가 아닌데 PowerShell을 실행했습니다")
        r = shortcut.ensure_shortcut(env=self.env, platform="linux", settings_path=self.settings,
                                     runner=boom)
        self.assertEqual(r["status"], "skipped")
        self.assertEqual(r["reason"], "not-windows")
        self.assertFalse(self._flag().get("shortcutCreated"))

    def test_creates_on_each_desktop_and_marks_flag(self):
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["status"], "created")
        self.assertEqual(len(r["created"]), 2)
        joined = "\n".join(self.calls)
        self.assertIn(os.path.join(self.desk, shortcut.LNK_NAME), joined)
        self.assertIn(os.path.join(self.od, "Desktop", shortcut.LNK_NAME), joined)
        self.assertIn(os.path.join(ROOT, shortcut.BAT_NAME), joined)
        f = self._flag()
        self.assertTrue(f["shortcutCreated"])
        self.assertFalse(f["autoUpdate"])          # 다른 설정은 보존

    def test_skips_when_shortcut_exists(self):
        open(os.path.join(self.desk, shortcut.LNK_NAME), "w").close()
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td,
                                     runner=lambda *a, **k: self.calls.append(a))
        self.assertEqual(r["status"], "already")
        self.assertEqual(self.calls, [])           # 한 곳에 있으면 더 만들지 않는다
        self.assertTrue(self._flag()["shortcutCreated"])

    def test_flag_prevents_repeat(self):
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump({"shortcutCreated": True, "shortcutIconVersion": icon.ICON_VERSION}, f)
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["status"], "skipped")
        self.assertEqual(r["reason"], "already-marked")
        self.assertEqual(self.calls, [])

    def test_failure_keeps_flag_false(self):
        logs = []
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td,
                                     runner=self._runner(1), log=logs.append)
        self.assertEqual(r["status"], "failed")
        self.assertEqual(len(r["failed"]), 2)
        self.assertFalse(self._flag().get("shortcutCreated"))
        self.assertTrue(any("만들지 못했습니다" in m for m in logs))

    def test_partial_keeps_flag_false(self):
        state = {"n": 0}

        def run(script, timeout=None):
            self.calls.append(script)
            state["n"] += 1
            return (0 if state["n"] == 1 else 1), ""

        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=run)
        self.assertEqual(r["status"], "partial")
        self.assertEqual(len(r["created"]), 1)
        self.assertEqual(len(r["failed"]), 1)
        self.assertFalse(self._flag().get("shortcutCreated"))

    def test_runner_exception_is_contained(self):
        def boom(*a, **k):
            raise OSError("powershell 없음")
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=boom)
        self.assertEqual(r["status"], "failed")
        self.assertTrue(all("powershell 없음" in str(x) or x for x in r["failed"]))

    def test_no_desktop_is_noop(self):
        r = shortcut.ensure_shortcut(env={"USERPROFILE": os.path.join(self.td, "없음")},
                                     platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["reason"], "no-desktop")
        self.assertEqual(self.calls, [])

    def test_async_does_not_raise(self):
        t = shortcut.ensure_shortcut_async(delay=0, env=self.env, platform="linux",
                                           settings_path=self.settings)
        if t is not None:
            t.join(timeout=3)
        self.assertFalse(self._flag().get("shortcutCreated"))


class BatFileTest(unittest.TestCase):
    """실행 bat은 순수 ASCII + CRLF — cmd 창에서 한글이 깨지지 않게."""

    def setUp(self):
        self.path = os.path.join(ROOT, shortcut.BAT_NAME)

    def test_bat_bytes(self):
        with open(self.path, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM이 있으면 cmd 첫 줄이 깨집니다")
        self.assertEqual([b for b in raw if b > 127], [], "ASCII 아닌 바이트가 있습니다")
        self.assertEqual(raw.replace(b"\r\n", b"").count(b"\n"), 0, "LF만 있는 줄이 있습니다")
        self.assertTrue(raw.endswith(b"\r\n"))

    def test_build_release_check_passes(self):
        import build_release
        info = build_release.check_ascii_bat(self.path)
        self.assertTrue(info["ascii"])
        self.assertEqual(info["lone_lf"], 0)
        self.assertTrue(info["ends_crlf"])

    def test_build_release_fixes_lf_and_bom(self):
        import build_release
        td = tempfile.mkdtemp()
        try:
            p = os.path.join(td, shortcut.BAT_NAME)
            with open(p, "wb") as f:
                f.write(b"\xef\xbb\xbf@echo off\necho hi\n")
            info = build_release.check_ascii_bat(p)
            self.assertTrue(info["changed"])
            with open(p, "rb") as f:
                fixed = f.read()
            self.assertEqual(fixed, b"@echo off\r\necho hi\r\n")
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_build_release_rejects_non_ascii(self):
        import build_release
        td = tempfile.mkdtemp()
        try:
            p = os.path.join(td, shortcut.BAT_NAME)
            with open(p, "wb") as f:
                f.write("@echo 히스토리메이커\r\n".encode("utf-8"))
            with self.assertRaises(RuntimeError):
                build_release.check_ascii_bat(p)
        finally:
            shutil.rmtree(td, ignore_errors=True)


class ServerWiringTest(unittest.TestCase):
    def test_server_imports_and_calls_shortcut(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_shortcut", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        self.assertTrue(hasattr(srv, "shortcut_mod"))
        self.assertTrue(hasattr(srv.shortcut_mod, "ensure_shortcut_async"))
        self.assertIn("shortcutCreated", util.DEFAULT_SETTINGS)
        self.assertFalse(util.load_settings().get("shortcutCreated"))


if __name__ == "__main__":
    unittest.main()
