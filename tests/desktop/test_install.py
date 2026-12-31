"""issue 0035 SCN-001：從 release bundle 安裝圖示、重複安裝、缺少套件與移除。"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import ROOT, polled_by_window

APP_ID = "io.github.raybird.TeleNexus"
HAS_GTK = subprocess.run(
    ["/usr/bin/python3", "-c", "import gi; gi.require_version('Adw', '1'); from gi.repository import Adw; Adw.Spinner"],
    capture_output=True, check=False,
).returncode == 0  # fmt: skip


def build_bundle(target: Path) -> Path:
    """執行 release.yml 真正的打包步驟，回傳解開後的部署檔。"""
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    script = re.search(r"- name: Package docker bundle\n.*?run: \|\n(.*?)\n\n", workflow, re.DOTALL)[1]
    script = script.replace("${{ steps.meta.outputs.version }}", "v9.9.9")
    source = target / "source"
    files = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    for name in files:
        if name and re.match(r"(desktop|skills|scripts|bot)/|\.env\.example|ai-config|LICENSE|docker-compose", name):
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, source / name)
    env = {**os.environ, "IMAGE_MAIN": "ghcr.io/raybird/telenexus", "IMAGE_MEMORIA": "ghcr.io/raybird/telenexus-memoria"}
    subprocess.run(["bash", "-e", "-c", script], cwd=source, env=env, check=True)
    subprocess.run(["tar", "-xzf", source / "dist/telenexus-docker-v9.9.9.tar.gz", "-C", target], check=True)
    return target / "telenexus-docker"


class InstallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        cls.bundle = build_bundle(cls.base)

    def setUp(self) -> None:
        # 家目錄刻意用需要跳脫的字元
        self.home = Path(tempfile.mkdtemp(prefix='家 $HOME `x` "q" %f ', dir=self.base))
        self.deployment = self.home / "部署 目錄"
        shutil.copytree(self.bundle, self.deployment)

    def run_script(self, *args, script=None, path=None):
        env = {"HOME": str(self.home), "PATH": path or "/usr/bin:/bin"}
        script = script or self.deployment / "desktop/install.sh"
        return subprocess.run(["bash", script, *args], env=env, capture_output=True, text=True, check=False, cwd="/")

    def files(self) -> list[str]:
        share = self.home / ".local"
        found = [*share.rglob("*"), *(self.home / ".config").rglob("*")]
        return sorted(str(path.relative_to(self.home)) for path in found if path.is_file() and "cache" not in path.name)

    @unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
    def test_install_twice_then_remove(self):
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stderr)
        installed = self.files()
        self.assertEqual(self.run_script().returncode, 0)
        self.assertEqual(self.files(), installed)
        self.assertEqual(sum(name.endswith(".desktop") for name in installed), 1)

        config = json.loads((self.home / ".config/telenexus-desktop/config.json").read_text())
        self.assertEqual(config, {"deployment": str(self.deployment)})

        launcher = self.home / f".local/share/applications/{APP_ID}.desktop"
        self.assertNotIn("sudo", first.stdout)
        check = subprocess.run(["desktop-file-validate", launcher], capture_output=True, text=True, check=False)
        self.assertEqual((check.returncode, check.stdout), (0, ""))
        # 由 GLib 依桌面環境的規則解析 Exec，確認得到的路徑可以執行
        code = (
            "import shlex, sys; from gi.repository import GLib, Gio;"
            "info = Gio.DesktopAppInfo.new_from_filename(sys.argv[1]);"
            "print(GLib.shell_parse_argv(info.get_commandline())[1][1].replace('%%', '%'))"
        )
        parsed = subprocess.run(["/usr/bin/python3", "-W", "ignore", "-c", code, launcher], capture_output=True, text=True, check=True)
        self.assertEqual(parsed.stdout.strip(), str(self.home / ".local/share/telenexus-desktop/telenexus-desktop"))

        # 應用程式選單的來源：GNOME 以 Gio.AppInfo 列出圖示
        listing = "from gi.repository import Gio; print(sum(a.get_id() == '%s.desktop' and a.should_show() for a in Gio.AppInfo.get_all()))"
        shown = subprocess.run(
            ["/usr/bin/python3", "-W", "ignore", "-c", listing % APP_ID],
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", "XDG_CURRENT_DESKTOP": "GNOME"},
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        self.assertEqual(shown.stdout.strip(), "1")

        # 部署移走之後仍可以從安裝的位置移除，部署本身不動
        before = sorted(path.name for path in self.deployment.iterdir())
        state = self.home / ".local/state/telenexus-desktop/key"
        state.mkdir(parents=True)
        with polled_by_window(state):  # 視窗還開著也能移除
            removed = self.run_script("--remove", script=self.home / ".local/share/telenexus-desktop/install.sh")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertEqual(self.files(), [])
        self.assertEqual(sorted(path.name for path in self.deployment.iterdir()), before)

    def test_missing_gtk_explains_and_leaves_nothing(self):
        script = self.deployment / "desktop/telenexus_desktop/theme.py"
        script.write_text(script.read_text().replace('gi.require_version("Adw", "1")', 'gi.require_version("Adw", "99")'))
        done = self.run_script()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1", done.stderr)
        self.assertEqual(self.files(), [])

    @unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
    def test_directory_that_is_not_a_deployment_is_refused(self):
        done = self.run_script(script=ROOT / "desktop/install.sh")  # 原始碼目錄：從原始碼建置，不能管理
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("不是用安裝程式建立的", done.stderr)
        self.assertEqual(self.files(), [])


if __name__ == "__main__":
    unittest.main()
