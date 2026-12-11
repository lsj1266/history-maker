# -*- coding: utf-8 -*-
"""v2.2.2 — 색깔 아이콘(.ico)·파비콘·바탕화면 바로가기(한글 경로·아이콘 갱신) 시험."""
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

import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("srv_icon", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


class IconFileTest(unittest.TestCase):
    def test_icon_exists_and_multi_size(self):
        path = icon.icon_path()
        self.assertTrue(os.path.isfile(path), path)
        from PIL import Image
        with Image.open(path) as im:
            self.assertEqual(im.format, "ICO")
            sizes = set(im.info.get("sizes") or [])
        for need in ((16, 16), (32, 32), (48, 48), (256, 256)):
            self.assertIn(need, sizes)

    def test_icon_is_colored(self):
        from PIL import Image
        with Image.open(icon.icon_path()) as im:
            im = im.convert("RGB")
            colors = im.getcolors(maxcolors=1000000) or []
        # 회색조가 아니라 색이 있는 픽셀이 넉넉히 있어야 한다
        colored = sum(n for n, (r, g, b) in colors if max(r, g, b) - min(r, g, b) > 30)
        self.assertGreater(colored, im.width * im.height * 0.05)

    def test_build_release_includes_icon(self):
        import build_release
        files = [rel for _full, rel in build_release.collect()]
        self.assertIn(icon.ICON_NAME, files)


class ShortcutIconTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.user = os.path.join(self.td, "user")
        self.desk = os.path.join(self.user, "Desktop")
        os.makedirs(self.desk)
        self.env = {"USERPROFILE": self.user}
        self.settings = os.path.join(self.td, "설정.json")
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _write_settings(self, data):
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def _runner(self, code=0):
        def run(script, timeout=None):
            self.calls.append(script)
            return code, "ok"
        return run

    def _read(self):
        with open(self.settings, encoding="utf-8") as f:
            return json.load(f)

    def test_ps1_sets_icon_location(self):
        ico = r"C:\히스토리메이커\히스토리메이커.ico"
        s = shortcut.build_ps1(r"C:\Users\김\Desktop\히스토리메이커.lnk",
                               r"C:\히스토리메이커\히스토리메이커_실행.bat", icon=ico)
        self.assertIn("$sc.IconLocation = '%s,0'" % ico, s)

    def test_korean_desktop_folder(self):
        user2 = os.path.join(self.td, "한글사용자")
        korean = os.path.join(user2, "바탕 화면")
        os.makedirs(korean)
        self.assertEqual(shortcut.desktop_dirs(env={"USERPROFILE": user2}), [korean])

    def test_virtual_desktop_probe_comes_first(self):
        real = os.path.join(self.td, "리다이렉트", "바탕 화면")
        os.makedirs(real)
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0),
                                     desktop_probe=lambda: real)
        self.assertIn(r["status"], ("created", "updated"))
        self.assertTrue(any(real in s for s in self.calls))

    def test_old_flag_without_icon_refreshes_existing_lnk(self):
        lnk = os.path.join(self.desk, shortcut.LNK_NAME)
        open(lnk, "w").close()
        self._write_settings({"shortcutCreated": True})  # v2.2.1에서 만든 상태
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["status"], "updated")
        self.assertEqual(len(self.calls), 1)
        self.assertIn("$sc.IconLocation", self.calls[0])
        self.assertIn('$sc.TargetPath = "$env:SystemRoot\\System32\\cmd.exe"', self.calls[0])
        self.assertIn("$sc.Arguments = '/c", self.calls[0])
        f = self._read()
        self.assertEqual(f["shortcutIconVersion"], icon.ICON_VERSION)
        self.assertTrue(f["shortcutCreated"])

    def test_old_flag_with_missing_lnk_creates_it(self):
        # 사용자 버그: shortcutCreated=true인데 .lnk가 사라진 경우
        self._write_settings({"shortcutCreated": True})
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["status"], "created")
        self.assertEqual(len(r["created"]), 1)
        self.assertIn("$sc.IconLocation", self.calls[0])

    def test_current_icon_version_stays_quiet(self):
        lnk = os.path.join(self.desk, shortcut.LNK_NAME)
        open(lnk, "w").close()
        self._write_settings({"shortcutCreated": True, "shortcutIconVersion": icon.ICON_VERSION})
        r = shortcut.ensure_shortcut(env=self.env, platform="win32", settings_path=self.settings,
                                     base=ROOT, home_dir=self.td, runner=self._runner(0))
        self.assertEqual(r["status"], "skipped")
        self.assertEqual(self.calls, [])


class FaviconTest(unittest.TestCase):
    def test_index_links_favicon(self):
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        self.assertIn('<link rel="icon"', html)
        self.assertIn("/favicon.ico", html)

    def test_server_serves_favicon_route(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn('"/favicon.ico"', src)
        self.assertIn("icon_mod.ensure_icon()", src)
        self.assertTrue(os.path.isfile(icon.icon_path()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
