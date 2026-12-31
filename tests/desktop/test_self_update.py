"""issue 0036 SCN-003、005～009：安裝與更新核心，搭配本機的假 release 伺服器。"""

import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from support import NEW, OLD, ROOT, DesktopCase, compose_text
from telenexus_desktop import config, installer, launch, progress, releases, worker
from telenexus_desktop.shell import OperationError
from test_install import HAS_GTK

NEWER = "v2.47.0"


def make_source(target: Path, version: str) -> Path:
    """一個版本的 desktop/；每個檔案都帶著版本，混到別的版本就看得出來。"""
    shutil.copytree(ROOT / "desktop", target, ignore=shutil.ignore_patterns("__pycache__", "VERSION"))
    for path in target.glob("telenexus_desktop/*.py"):
        path.write_text(path.read_text() + f"# {version}\n")
    for name in ("telenexus-desktop", "install.sh"):
        (target / name).write_text((target / name).read_text() + f"# {version}\n")
    if version:
        (target / "VERSION").write_text(version + "\n")
    return target


def tree(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob("*") if path.is_file() and "__pycache__" not in path.parts
    }  # fmt: skip


class CoreCase(DesktopCase):
    def setUp(self) -> None:
        super().setUp()
        self.patch(mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root / "share"), "XDG_CONFIG_HOME": str(self.root / "config")}))
        self.app = installer.app_dir()
        self.old = make_source(self.root / "old", OLD)
        self.new = make_source(self.root / "new", NEW)

    def leftovers(self) -> list[Path]:
        return list(self.app.parent.glob(f".{self.app.name}.*"))

    def launcher(self) -> Path:
        return self.app.parent / "applications" / f"{installer.APP_ID}.desktop"


class ReplaceTest(CoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.patch(mock.patch.object(installer, "_self_check"))  # 自我檢查另外測，這裡只看替換

    def interrupted_install(self, stop_at: int, how) -> bool:
        """在子程序安裝，第 stop_at 個檔案操作時中斷；回傳有沒有真的中斷到。"""
        child = os.fork()
        if child == 0:
            count = 0
            watched = ("open", "os.", "shutil.", "tempfile.", "ctypes.", "subprocess.")

            def hook(event, _args):
                nonlocal count
                if event.startswith(watched):
                    count += 1
                    if count == stop_at:
                        how()

            code = 0
            try:
                installer._swap.__globals__["ctypes"].CDLL(None)  # 先載入，避免 import 也算進去
                sys.addaudithook(hook)
                installer.install(self.new, None)
            except BaseException:  # noqa: BLE001
                code = 1
            os._exit(code)
        _, status = os.waitpid(child, 0)
        return status != 0

    def assert_usable(self, stop_at: int) -> None:
        self.assertTrue(tree(self.app) in (tree(self.old), tree(self.new)), f"第 {stop_at} 個操作中斷後，內容不是完整的版本")
        self.assertIn(str(self.app / "telenexus-desktop"), self.launcher().read_text())

    def test_killed_at_any_point_leaves_a_complete_version(self):
        seen, stop_at = set(), 0
        while True:
            stop_at += 1
            shutil.rmtree(self.app, ignore_errors=True)
            installer.install(self.old, self.path)
            if not self.interrupted_install(stop_at, lambda: os.kill(os.getpid(), signal.SIGKILL)):
                break
            self.assert_usable(stop_at)
            seen.add(installer.version(self.app))
        self.assertGreater(stop_at, 50)
        self.assertEqual(seen, {OLD, NEW}, "要涵蓋替換前後")
        installer.install(self.new, None)
        self.assertEqual(self.leftovers(), [], "中斷留下的暫存要清掉")

    def test_error_at_any_point_leaves_a_complete_version(self):
        def fail():
            raise OSError(28, "No space left on device")

        stop_at = 0
        while True:
            stop_at += 1
            shutil.rmtree(self.app, ignore_errors=True)
            installer.install(self.old, self.path)
            self.interrupted_install(stop_at, fail)
            self.assert_usable(stop_at)
            if stop_at > 50 and installer.version(self.app) == NEW and not self.leftovers():
                break
            self.assertLess(stop_at, 400)

    def test_file_system_without_exchange(self):
        installer.install(self.old, self.path)
        library = mock.Mock(renameat2=mock.Mock(return_value=-1))
        with mock.patch.object(installer.ctypes, "CDLL", return_value=library):
            installer.install(self.new, None)
            library.renameat2.assert_called_once()
        self.assertTrue(tree(self.app) == tree(self.new))
        self.assertEqual(self.leftovers(), [])

    def test_older_version_does_not_replace_newer(self):
        other = self.root / "other"
        other.mkdir()
        (other / "docker-compose.yml").write_text(compose_text(OLD))
        installer.install(self.new, self.path)
        for source in (self.old, make_source(self.root / "none", "")):
            message = installer.install(source, other)
            self.assertIn(f"已安裝較新的 {NEW}", message)
            self.assertTrue(tree(self.app) == tree(self.new))
            self.assertEqual(config.load_deployment(), other)

    def test_version_without_number_is_the_oldest(self):
        installer.install(make_source(self.root / "none", ""), self.path)  # v2.46.0 裝的沒有版本
        installer.install(self.old, None)
        self.assertTrue(tree(self.app) == tree(self.old))
        self.assertEqual(config.load_deployment(), self.path)

    def test_menu_that_cannot_be_written(self):
        blocked = self.app.parent / "applications"
        blocked.parent.mkdir(parents=True)
        blocked.write_text("")  # 不是資料夾，圖示寫不進去
        with self.assertRaises(OperationError):
            installer.install(self.old, self.path)
        self.assertFalse(self.app.exists(), "第一次安裝失敗，不留下沒有圖示的程式")
        blocked.unlink()
        installer.install(self.old, self.path)
        shutil.rmtree(blocked)
        blocked.write_text("")
        with self.assertRaises(OperationError):
            installer.install(self.new, None)
        self.assertTrue(tree(self.app) == tree(self.old), "回報失敗時還是原本的版本")

    def test_not_a_deployment_changes_nothing(self):
        installer.install(self.old, self.path)
        with self.assertRaises(OperationError):
            installer.install(self.new, self.root)
        self.assertTrue(tree(self.app) == tree(self.old))
        self.assertEqual(config.load_deployment(), self.path)


class ReleaseServer:
    """假的 GitHub：最新版、指定版本與部署檔。"""

    def __init__(self, case: CoreCase) -> None:
        self.tag, self.bundle = NEWER, b""
        self.release = {}
        self.cut = False
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/bundle":
                    body = server.bundle
                elif self.path in ("/latest", f"/tags/{server.tag}"):
                    body = json.dumps(server.release).encode()
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[: len(body) // 2] if server.cut and self.path == "/bundle" else body)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()
        case.addCleanup(self.http.server_close)
        case.addCleanup(self.http.shutdown)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        case.patch(mock.patch.object(releases, "LATEST_URL", f"{self.url}/latest"))
        case.patch(mock.patch.object(releases, "TAG_URL", f"{self.url}/tags/{{tag}}"))

    def publish(self, desktop: Path) -> None:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.add(desktop, "telenexus-docker/desktop")
            tar.add(ROOT / "docker-compose.release.yml", "telenexus-docker/docker-compose.yml")
            tar.add(ROOT / "scripts/install.sh", "telenexus-docker/scripts/install.sh")
        self.bundle = buffer.getvalue()
        self.release = {"tag_name": self.tag, "draft": False, "prerelease": False, "body": "", "assets": [
            {"name": f"telenexus-docker-{self.tag}.tar.gz", "browser_download_url": f"{self.url}/bundle",
             "digest": f"sha256:{hashlib.sha256(self.bundle).hexdigest()}"}]}  # fmt: skip


DOWNLOAD_BUNDLE = releases.download_bundle  # support 會換成假的，這裡要用真的


class UpdateAppTest(CoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.patch(mock.patch.object(releases, "download_bundle", DOWNLOAD_BUNDLE))
        self.server = ReleaseServer(self)
        self.newer = make_source(self.root / "newer", NEWER)
        self.server.publish(self.newer)
        with mock.patch.object(installer, "_self_check"):
            installer.install(self.old, self.path)

    def update(self) -> dict:
        worker.execute(self.path, "update-app", NEWER)
        return progress.read_progress(self.path)

    def assert_not_updated(self, *words: str) -> None:
        before = tree(self.app)
        data = self.update()
        self.assertEqual(data["status"], "failed")
        for word in words:
            self.assertIn(word, data["message"] + data["detail"])
        self.assertTrue(tree(self.app) == before)
        self.assertEqual(self.leftovers(), [])

    @unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
    def test_updates_only_the_app(self):
        files = tree(self.path)
        data = self.update()
        self.assertEqual((data["status"], data["to_version"]), ("succeeded", NEWER), data)
        self.assertTrue(tree(self.app) == tree(self.newer))
        self.assertEqual(self.state["calls"], [], "更新桌面程式不能執行任何 docker 命令")
        self.assertTrue(tree(self.path) == files)
        self.assertEqual(config.load_deployment(), self.path)

    def test_content_that_does_not_match_is_not_used(self):
        self.server.bundle += b"x"
        self.assert_not_updated("SHA-256 不符")

    def test_missing_digest_is_refused(self):
        for digest in (None, "", "md5:123"):
            self.server.release["assets"][0]["digest"] = digest
            self.assert_not_updated("沒有提供", "SHA-256")

    def test_only_published_releases(self):
        for key in ("draft", "prerelease"):
            with mock.patch.dict(self.server.release, {key: True}):
                self.assert_not_updated("不是可以使用的正式版")

    def test_interrupted_download(self):
        self.server.cut = True
        self.assert_not_updated("SHA-256 不符")

    def test_offline(self):
        self.server.http.shutdown()
        self.server.http.server_close()
        self.assert_not_updated("連不到 GitHub")

    def test_version_that_cannot_run_here(self):
        app = self.newer / "telenexus_desktop" / "theme.py"
        app.write_text(app.read_text().replace('gi.require_version("Adw", "1")', 'gi.require_version("Adw", "99")'))
        self.server.publish(self.newer)
        self.assert_not_updated("無法執行這個版本", "sudo apt install python3-gi", "原因：")

    @unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
    def test_later_version_may_bring_new_kinds_of_files(self):
        """執行更新的是舊版；新版多了它不認得的檔案，也要完整裝上。"""
        (self.newer / "style.css").write_text("x")
        (self.newer / "telenexus_desktop/ui").mkdir()
        (self.newer / "telenexus_desktop/ui/__init__.py").write_text(
            "from pathlib import Path\nPath(__file__).parents[2].joinpath('style.css').read_text()\n"
        )
        app = self.newer / "telenexus_desktop/app.py"
        app.write_text(app.read_text().replace("from . import launch", "from . import ui  # noqa\nfrom . import launch", 1))
        self.server.publish(self.newer)
        self.assertEqual(self.update()["status"], "succeeded")
        self.assertTrue(tree(self.app) == tree(self.newer))
        done = subprocess.run([installer.PYTHON, "-B", self.app / "telenexus-desktop", "--check"], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
    def test_version_that_needs_files_outside_its_folder(self):
        """檢查的要是安裝後的樣子，而不是下載的整包。"""
        app = self.newer / "telenexus_desktop/app.py"
        app.write_text(app.read_text() + "\n(Path(__file__).parents[2] / 'docker-compose.yml').read_text()\n")
        self.server.publish(self.newer)
        self.assert_not_updated("無法執行這個版本")

    def test_bundle_with_another_version(self):
        self.server.publish(self.new)
        self.assert_not_updated("沒有相同版本的桌面程式")

    def test_not_while_another_operation_runs(self):
        before = tree(self.app)
        with progress.operation_lock(self.path), self.assertRaisesRegex(OperationError, "另一個操作正在進行"):
            worker.execute(self.path, "update-app", NEWER)
        self.assertTrue(tree(self.app) == before)

    def test_interrupted_update_explains_the_app_still_works(self):
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "update-app", worker.APP_STEPS)
        data = progress.read_progress(self.path)
        self.assertEqual(data["status"], "interrupted")
        self.assertIn("桌面程式仍可使用", data["message"])


class RefreshAfterUpgradeTest(CoreCase):
    """升級前沒有更新桌面程式，服務升級後再試一次。"""

    def setUp(self) -> None:
        super().setUp()
        self.patch(mock.patch.object(releases, "download_bundle", DOWNLOAD_BUNDLE))
        self.patch(mock.patch.object(installer, "_self_check"))
        self.patch(mock.patch.object(installer, "is_installed_copy", return_value=True))
        self.server = ReleaseServer(self)
        self.newer = make_source(self.root / "newer", NEWER)
        self.server.publish(self.newer)
        installer.install(self.old, self.path)
        # 部署目錄裡的是 install.sh 另外下載的，沒有核對過，不能使用
        shutil.copytree(self.newer, self.path / "desktop")
        (self.path / "desktop/telenexus_desktop/app.py").write_text("tampered")

    def test_uses_verified_content(self):
        self.assertIn("新版的控制程式", worker._refresh_app(NEWER))
        self.assertTrue(tree(self.app) == tree(self.newer))

    def test_content_that_does_not_match_is_not_used(self):
        self.server.bundle += b"x"
        with self.assertRaises(OperationError):
            worker._refresh_app(NEWER)
        self.assertTrue(tree(self.app) == tree(self.old))

    def test_nothing_to_do_when_already_updated(self):
        installer.install(self.newer, None)
        with mock.patch.object(releases, "download_bundle") as download:
            self.assertEqual(worker._refresh_app(NEWER), "")
            self.assertEqual(worker._refresh_app(NEW), "")
        download.assert_not_called()


class WorkerProcessTest(CoreCase):
    def test_files_in_the_current_directory_are_not_loaded(self):
        here = self.root / "here"
        here.mkdir()
        (here / "random.py").write_text("raise SystemExit(7)\n")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(here)
        self.assertEqual(launch.start_worker(self.path, "start").wait(timeout=60), 0)


if __name__ == "__main__":
    unittest.main()
