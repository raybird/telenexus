"""issue 0036 SCN-001～003、009：一行指令安裝。curl、docker 都是假的，其餘照實執行。"""

import hashlib
import json
import os
import pty
import select
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from support import OLD, ROOT, compose_text
from test_install import APP_ID, HAS_GTK, build_bundle

SCRIPT = ROOT / "scripts/install-desktop.sh"
API = "https://api.github.com/repos/raybird/telenexus/releases/latest"
BUNDLE = "https://github.com/raybird/telenexus/releases/download/v9.9.9/telenexus-docker-v9.9.9.tar.gz"
# 只認得這兩個網址：抓到別的地方（例如開發分支）就失敗
CURL = f"""#!/usr/bin/env bash
FAKE="${{0%/*}}"
echo "$@" >> "$FAKE/curl.log"
while [ $# -gt 1 ]; do [ "$1" = -o ] && out="$2"; shift; done
case "$1" in
  {API}) cp "$FAKE/release.json" "$out" ;;
  {BUNDLE}) cp "$FAKE/bundle.tar.gz" "$out" ;;
  *) exit 22 ;;
esac
"""
DOCKER = """#!/usr/bin/env bash
FAKE="${0%/*}"
echo "$@" >> "$FAKE/docker.log"
[ -e "$FAKE/containers.json" ] || { echo "Cannot connect to the Docker daemon" >&2; exit 1; }
case "$1" in
  ps) case "$2" in *a*) python3 -c 'import json,sys; [print(i) for i, _ in enumerate(json.load(open(sys.argv[1])))]' "$FAKE/containers.json" ;; esac ;;
  inspect) cat "$FAKE/containers.json" ;;
  *) exit 64 ;;
esac
"""


@unittest.skipUnless(HAS_GTK, "沒有 GTK 4 與 libadwaita")
class OneLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        build_bundle(cls.base)
        cls.dist = cls.base / "source/dist"

    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp(prefix="家 ", dir=self.base))
        self.fake = self.home / "fake"
        self.fake.mkdir()
        for name, text in {"curl": CURL, "docker": DOCKER}.items():
            (self.fake / name).write_text(text)
            (self.fake / name).chmod(0o755)
        shutil.copy(self.dist / "telenexus-docker-v9.9.9.tar.gz", self.fake / "bundle.tar.gz")
        self.publish()
        self.containers()

    def publish(self, **asset) -> None:
        digest = hashlib.sha256((self.fake / "bundle.tar.gz").read_bytes()).hexdigest()
        item = {"name": "telenexus-docker-v9.9.9.tar.gz", "browser_download_url": BUNDLE, "digest": f"sha256:{digest}", **asset}
        (self.fake / "release.json").write_text(json.dumps({"tag_name": "v9.9.9", "assets": [item]}))

    def deploy(self, name: str) -> Path:
        """還沒有桌面程式的舊版部署。"""
        path = self.home / name
        path.mkdir()
        (path / "docker-compose.yml").write_text(compose_text(OLD))
        return path

    def containers(self, *paths: Path) -> None:
        (self.fake / "containers.json").write_text(json.dumps(
            [{"Config": {"Labels": {"com.docker.compose.project.working_dir": str(path)}}} for path in paths]
        ))  # fmt: skip

    def env(self) -> dict:
        return {"HOME": str(self.home), "PATH": f"{self.fake}:/usr/bin:/bin", "TMPDIR": str(self.fake)}

    def run_line(self, *args, cwd="/"):
        """和 curl … | bash 一樣從 stdin 讀入；沒有終端機可以詢問。"""
        with SCRIPT.open() as script:
            return subprocess.run(
                ["bash", "-s", "--", *args], stdin=script, env=self.env(), cwd=cwd, capture_output=True, text=True,
                check=False, start_new_session=True,
            )  # fmt: skip

    def run_with_terminal(self, answer: str) -> str:
        child, terminal = pty.fork()
        if child == 0:
            os.chdir("/")
            os.execve("/usr/bin/bash", ["bash", "-c", f"cat '{SCRIPT}' | bash"], self.env())
        output, end = b"", time.monotonic() + 30
        answered = False
        while time.monotonic() < end:
            if select.select([terminal], [], [], 0.1)[0]:
                try:
                    chunk = os.read(terminal, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
            if not answered and "要管理哪一個".encode() in output:
                os.write(terminal, answer.encode())
                answered = True
        os.waitpid(child, 0)
        os.close(terminal)
        return output.decode()

    def installed(self) -> list[str]:
        found = [p for folder in (".local", ".config") for p in (self.home / folder).rglob("*") if p.is_file()]
        return sorted(str(p.relative_to(self.home)) for p in found if "cache" not in p.name and p.name != "install.lock")

    def managed(self) -> Path:
        return Path(json.loads((self.home / ".config/telenexus-desktop/config.json").read_text())["deployment"])

    def assert_refused(self, done, *words) -> None:
        self.assertNotEqual(done.returncode, 0)
        for word in words:
            self.assertIn(word, done.stderr)
        self.assertEqual(self.installed(), [])
        self.assertEqual([p.name for p in self.fake.iterdir() if p.name.startswith("tmp")], [], "暫存要清掉")

    def test_finds_the_only_deployment_and_leaves_it_alone(self):
        path = self.deploy("舊版 部署")
        source = self.home / "source"  # 從原始碼建置的容器不算部署
        source.mkdir()
        (source / "docker-compose.yml").write_text("services:\n  telenexus:\n    build: .\n")
        self.containers(source, path)
        done = self.run_line()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(str(path), done.stdout)
        self.assertEqual(self.managed(), path)
        self.assertTrue((self.home / f".local/share/applications/{APP_ID}.desktop").is_file())
        self.assertEqual((self.home / ".local/share/telenexus-desktop/VERSION").read_text(), "v9.9.9\n")
        self.assertEqual([p.name for p in path.iterdir()], ["docker-compose.yml"])
        self.assertEqual((path / "docker-compose.yml").read_text(), compose_text(OLD))
        commands = {line.split()[0] for line in (self.fake / "docker.log").read_text().splitlines()}
        self.assertEqual(commands, {"ps", "inspect"}, "只能查詢，不能操作服務")
        self.assertEqual(self.run_line().returncode, 0, "重複安裝")

    def test_no_deployment(self):
        self.assert_refused(self.run_line(), "找不到 TeleNexus 部署", "docs/installation.md", "bash -s -- 部署資料夾")

    def test_several_deployments_without_a_terminal(self):
        paths = [self.deploy("a"), self.deploy("b")]
        self.containers(*paths)
        self.assert_refused(self.run_line(), *map(str, paths), "bash -s -- 部署資料夾")

    def test_several_deployments_asks(self):
        paths = [self.deploy("a"), self.deploy("b")]
        self.containers(*paths)
        output = self.run_with_terminal("9\n2\n")
        self.assertEqual(self.managed(), paths[1], output)
        self.assertIn("目前管理的", self.run_with_terminal("\n"))
        self.assertEqual(self.managed(), paths[1], "直接 Enter 維持目前的")

    def test_chosen_directory(self):
        paths = [self.deploy("a"), self.deploy("b")]
        self.containers(*paths)
        self.assertEqual(self.run_line("b", cwd=self.home).returncode, 0, "相對路徑以執行時的位置為準")
        self.assertEqual(self.managed(), paths[1])
        (self.fake / "containers.json").unlink()
        self.assertEqual(self.run_line().returncode, 0, "Docker 沒開時，已安裝的仍可更新")
        self.assertEqual(self.managed(), paths[1])

    def test_files_in_the_current_directory_are_not_loaded(self):
        path = self.deploy("a")
        self.containers(path)
        here = self.home / "別人放的檔案"
        (here / "telenexus_desktop").mkdir(parents=True)
        for name in ("random.py", "tarfile.py", "json.py", "telenexus_desktop/__init__.py", "telenexus_desktop/installer.py"):
            (here / name).write_text(f"open({str(self.home / 'loaded')!r}, 'w'); raise SystemExit(7)\n")
        done = self.run_line(cwd=here)
        self.assertFalse((self.home / "loaded").exists())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.managed(), path)

    @unittest.skipIf(os.geteuid() == 0, "root 讀得到所有檔案")
    def test_deployment_of_another_user_is_skipped(self):
        locked, own = self.deploy("locked"), self.deploy("own")
        self.containers(locked, own)
        for target in (locked, locked / "docker-compose.yml"):
            mode = target.stat().st_mode
            target.chmod(0)
            self.addCleanup(target.chmod, mode)
            done = self.run_line()
            target.chmod(mode)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(f"略過沒有權限讀取的部署：{locked}", done.stderr)
            self.assertEqual(self.managed(), own)

    def test_moved_deployment(self):
        old = self.deploy("old")
        self.containers(old)
        self.assertEqual(self.run_line().returncode, 0)
        new = old.rename(self.home / "new")
        done = self.run_line()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("bash -s -- 部署資料夾", done.stderr)
        self.assertEqual(self.run_line(str(new)).returncode, 0)
        self.assertEqual(self.managed(), new)

    def test_wrong_directory(self):
        self.assert_refused(self.run_line("missing"), "找不到部署目錄：missing")
        self.assert_refused(self.run_line(str(self.fake)), "找不到部署目錄")

    def test_docker_is_not_running(self):
        (self.fake / "containers.json").unlink()
        self.assert_refused(self.run_line(), "Docker")

    def test_content_that_cannot_be_trusted(self):
        self.containers(self.deploy("a"))
        for digest, word in (("sha256:" + "0" * 64, "SHA-256 不符"), (None, "沒有提供 v9.9.9 的 SHA-256"), ("sha256:x", "沒有提供")):
            self.publish(digest=digest)
            self.assert_refused(self.run_line(), word)
        self.publish(browser_download_url="https://example.com/x")
        self.assert_refused(self.run_line(), "沒有可以使用的正式版")
        self.publish(name="other")
        self.assert_refused(self.run_line(), "沒有可以使用的正式版")

    def test_failure_keeps_the_installed_version(self):
        self.containers(self.deploy("a"))
        self.assertEqual(self.run_line().returncode, 0)
        app = self.home / ".local/share/telenexus-desktop"
        before = {p: p.read_bytes() for p in app.rglob("*") if p.is_file()}
        (self.fake / "release.json").unlink()
        offline = self.run_line()
        self.assertIn("無法向 GitHub 查詢", offline.stderr)
        self.publish()
        (self.fake / "bundle.tar.gz").unlink()
        self.assertIn("下載 v9.9.9 失敗", self.run_line().stderr)
        self.assertEqual({p: p.read_bytes() for p in app.rglob("*") if p.is_file()}, before)

    def test_truncated_script_does_nothing(self):
        text = SCRIPT.read_text()
        self.containers(self.deploy("a"))
        for cut in (len(text) // 3, len(text) // 2, len(text) - 12):
            subprocess.run(["bash"], input=text[:cut], env=self.env(), text=True, capture_output=True, check=False)
            self.assertFalse((self.fake / "curl.log").exists(), cut)

    def test_root_is_refused(self):
        (self.fake / "id").write_text("#!/bin/sh\necho 0\n")
        (self.fake / "id").chmod(0o755)
        self.assert_refused(self.run_line(), "不要加 sudo")

    def test_release_attaches_the_same_script(self):
        self.assertEqual((self.dist / "install-desktop.sh").read_bytes(), SCRIPT.read_bytes())
        self.assertEqual(sorted(p.name for p in self.dist.iterdir()), ["install-desktop.sh", "telenexus-docker-v9.9.9.tar.gz"])


if __name__ == "__main__":
    unittest.main()
