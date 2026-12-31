"""合成的部署目錄，搭配 fake_docker.py。"""

import fcntl
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "desktop"))

from telenexus_desktop import deployment, progress, releases, upgrade  # noqa: E402
from telenexus_desktop.deployment import Deployment  # noqa: E402

TOKEN = "123456789:" + "A" * 35
OLD, NEW = "v2.45.0", "v2.46.0"
SERVICES = ("telenexus", "agent-runner", "memoria", "tunnel-manager")


def compose_text(tag: str) -> str:
    return (
        "services:\n  telenexus:\n"
        f"    image: ghcr.io/raybird/telenexus:{tag}\n"
        f"  memoria:\n    image: ghcr.io/raybird/telenexus-memoria:{tag}\n"
    )


INSTALLER = f"""#!/usr/bin/env bash
set -euo pipefail
[ "$1 $2 $3" = "--upgrade --version {NEW}" ]
if [ -t 0 ]; then exit 9; fi
if : < /dev/tty; then exit 9; fi 2>/dev/null
sed -i 's/:{OLD}/:{NEW}/' docker-compose.yml
docker compose up -d --force-recreate
echo "部署完成 TELEGRAM_TOKEN={TOKEN}"
"""


@contextmanager
def polled_by_window(state: Path):
    """視窗每秒查一次進度，會短暫占用鎖。"""
    with (state / "lock").open("a") as file:
        fcntl.flock(file, fcntl.LOCK_SH)
        timer = threading.Timer(0.3, lambda: fcntl.flock(file, fcntl.LOCK_UN))
        timer.start()
        yield
        timer.join()


class DesktopCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        shutil.copy(ROOT / "tests" / "desktop" / "fake_docker.py", self.bin / "docker")
        self.path = self.root / "部署 目錄"
        self.path.mkdir()
        (self.path / "docker-compose.yml").write_text(compose_text(OLD))
        (self.path / ".env").write_text(f"TELEGRAM_TOKEN={TOKEN}\nWEB_AUTH_TOKEN='web-secret'\nWEB_PORT=3030\n")
        (self.path / "ai-config.yaml").write_text("model: mock/a\n")
        for name, content in {"data/moltbot.db": "history", "skills/x/SKILL.md": "x", "bot/AGENTS.md": "bot"}.items():
            file = self.path / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        for key in ("memoria_data", "opencode_auth", "opencode_config", "tunnel_key"):
            volume = self.bin / "volumes" / f"tn_{key}"
            volume.mkdir(parents=True)
            (volume / "content").write_text(key)
        self.set_state(
            project="tn", working_dir=str(self.path), calls=[], fail={}, health_after_up={},
            work={"telenexus": [[0, 0]], "agent-runner": [[0, 0]]},
            images=[f"ghcr.io/raybird/telenexus:{OLD}", f"ghcr.io/raybird/telenexus-memoria:{OLD}"],
            boxes={
                name: {
                    "state": "running", "health": "healthy",
                    "image": f"ghcr.io/raybird/telenexus{'-memoria' if name == 'memoria' else ''}:{OLD}",
                }
                for name in SERVICES
            },
        )  # fmt: skip
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state"),
            # 執行者自己設定的位置也要換掉，否則會寫進已安裝的桌面程式
            "XDG_CONFIG_HOME": str(self.root / ".config"), "XDG_DATA_HOME": str(self.root / ".local/share"),
        }  # fmt: skip
        self.patch(mock.patch.dict(os.environ, env))
        self.patch(mock.patch.object(deployment, "POLL_SECONDS", 0.01))
        for name, value in {"HEALTH_TIMEOUT": 0.05, "RESUME_TIMEOUT": 0.05, "IDLE_TIMEOUT": 30.0, "IDLE_POLL": 0.01}.items():
            self.patch(mock.patch.object(upgrade, name, value))
        self.installer = INSTALLER
        self.patch(mock.patch.object(releases, "download_bundle", self.fake_bundle))
        self.deployment = Deployment(self.path)

    def patch(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def fake_bundle(self, tag: str, target: Path) -> Path:
        bundle = target / "telenexus-docker"
        (bundle / "scripts").mkdir(parents=True)
        (bundle / "docker-compose.yml").write_text(compose_text(tag))
        (bundle / "scripts" / "install.sh").write_text(self.installer)
        return bundle

    def polled_by_window(self):
        return polled_by_window(progress.state_dir(self.path))

    # --- 假 docker 的狀態 --------------------------------------------------

    @contextmanager
    def state_lock(self):
        with (self.bin / "state.lock").open("a") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            yield

    @property
    def state(self) -> dict:
        with self.state_lock():
            return json.loads((self.bin / "state.json").read_text())

    def set_state(self, **values) -> None:
        self._change_state(lambda state: state.update(values))

    def _change_state(self, change) -> None:
        """讀與寫在同一次鎖定裡，才不會蓋掉假 docker 同時寫入的內容。"""
        file = self.bin / "state.json"
        with self.state_lock():
            current = json.loads(file.read_text()) if file.exists() else {}
            change(current)
            file.write_text(json.dumps(current))

    def set_box(self, name: str, **values) -> None:
        new = {"state": "running", "health": "healthy", "image": f"ghcr.io/raybird/telenexus-memoria:{OLD}"}
        self._change_state(lambda state: state["boxes"].setdefault(name, new).update(values))

    def make_backup(self, name: str) -> Path:
        """和升級流程建立的備份相同的結構。"""
        folder = self.path / "backups" / name
        folder.mkdir(parents=True)
        contents = {"files.tar.gz": "files", "memoria_data.tar.gz": "memory", "restore.sh": "#!/bin/sh\n"}
        for file, text in contents.items():
            (folder / file).write_text(text)
        listed = {file: {"bytes": len(text), "sha256": ""} for file, text in contents.items() if file != "restore.sh"}
        (folder / "manifest.json").write_text(json.dumps({"files": listed}))
        return folder

    def running(self) -> list[str]:
        return sorted(name for name, box in self.state["boxes"].items() if box["state"] == "running")

    def actions(self) -> list[str]:
        """會改變狀態的命令，依執行順序。"""
        found = []
        for call in self.state["calls"]:
            if call[0] == "compose":
                name = next((item for item in call[1:] if item in ("stop", "start", "up", "down", "rm", "kill")), None)
            else:
                name = {"pull": "pull", "stop": "stop", "start": "start", "run": "backup" if "tar" in call else None}.get(call[0])
            if name and (not found or found[-1] != name):
                found.append(name)
        return found
