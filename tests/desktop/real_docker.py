"""以真正的 Docker 走一次：安裝舊版 → 升級失敗與恢復 → 升級成功 → 用 restore.sh 退回（issue 0035 首要驗證）。

手動執行，不在 npm test 裡：需要網路、兩個版本的映像與幾分鐘。
    /usr/bin/python3 -B tests/desktop/real_docker.py v2.45.0 v2.45.1 [工作目錄]
使用獨立的專案名稱、連接埠與合成資料，結束時只刪除自己建立的專案。
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "desktop"))
from telenexus_desktop import releases, upgrade, worker  # noqa: E402
from telenexus_desktop.deployment import Deployment  # noqa: E402
from telenexus_desktop.progress import read_progress  # noqa: E402
from telenexus_desktop.shell import run  # noqa: E402

OLD, NEW = sys.argv[1:3]
PORT = 3990
TOKEN = "1:" + "lab-fake-token" * 3
worker.READY_TIMEOUT = 60.0
upgrade.HEALTH_TIMEOUT = 90.0
SEEDS = {"memoria_data": "/data", "opencode_auth": "/home/node/.local/share/opencode", "opencode_config": "/home/node/.config/opencode"}


def say(text):
    print(f"{time.strftime('%T')} {text}", flush=True)


def others(project):
    """其他專案的容器與 volume；整個過程都不能變。"""
    boxes = run(["docker", "ps", "-a", "--no-trunc", "--format", '{{.ID}} {{.Names}} {{.State}} {{.Label "com.docker.compose.project"}}'])
    volumes = run(["docker", "volume", "ls", "-q"])
    return sorted(line for line in (boxes + volumes).splitlines() if project not in line)


def seed(deployment, text):
    (deployment.path / "data" / "lab-seed.txt").write_text(text)
    for key, name in volumes(deployment).items():
        # 容器啟動時會把 opencode 的檔案改成 PUID 擁有；memoria 不會，用特別的擁有者確認有保留
        owner = 1234 if key == "memoria_data" else os.getuid()
        run(["docker", "run", "--rm", "--network", "none", "--user", "0:0", "-v", f"{name}:/to", "--entrypoint", "sh",
             f"ghcr.io/raybird/telenexus:{OLD}", "-c", f"echo '{key} {text}' > /to/lab-seed.txt && chmod 600 /to/lab-seed.txt && chown {owner}:{owner} /to/lab-seed.txt"])  # fmt: skip


def volumes(deployment):
    declared = deployment.config()["volumes"]
    return {key: declared[key]["name"] for key in SEEDS}


def seeds(deployment):
    found = {"data": (deployment.path / "data" / "lab-seed.txt").read_text().strip()}
    for key, name in volumes(deployment).items():
        found[key] = run(["docker", "run", "--rm", "--network", "none", "--user", "0:0", "-v", f"{name}:/from:ro", "--entrypoint", "sh",
                          f"ghcr.io/raybird/telenexus:{OLD}", "-c", "cat /from/lab-seed.txt; stat -c '%u:%g %a' /from/lab-seed.txt"]).strip()  # fmt: skip
    return found


def versions(deployment):
    return {box.service: (box.image.rpartition(":")[2], box.state, box.health) for box in deployment.containers()}


def main(base: Path) -> None:
    project = f"tn0035lab{os.getpid()}"
    path = base / project
    path.mkdir()
    before = others(project)
    os.environ["XDG_STATE_HOME"] = str(base / "state")
    deployment = Deployment(path)
    try:
        bundle = releases.download_bundle(OLD, base)
        for item in bundle.iterdir():
            item.rename(path / item.name)
        bundle.rmdir()
        (path / "data").mkdir()
        (path / "workspace").mkdir()
        (path / "ai-config.yaml").write_text("provider: opencode\nmodel: mock/none\n")
        (path / ".env").write_text(
            f"PUID={os.getuid()}\nPGID={os.getgid()}\nMODEL_HEALTH_CHECK_ENABLED=false\nWEB_AUTH_TOKEN=lab-web-secret\n"
            f"TELEGRAM_TOKEN={TOKEN}\nALLOWED_USER_ID=1\nMEMORIA_VECTOR_ENABLED=0\n"
        )
        (path / "docker-compose.override.yml").write_text(
            f"services:\n  telenexus:\n    ports: !override ['127.0.0.1:{PORT}:3030']\n"
            "    extra_hosts: ['api.telegram.org:127.0.0.1']\n"  # 假 token 也不要送到 Telegram
        )
        assert deployment.project == project
        assert worker.execute(path, "start"), read_progress(path)
        say(f"{OLD} 已啟動：{versions(deployment)}")
        seed(deployment, "before")
        expected = seeds(deployment)

        # 1. 備份途中失敗：要恢復成原本的樣子。以不存在的 tar 模擬
        real = upgrade.Upgrade._tool
        upgrade.Upgrade._tool = lambda self, entry, mounts: real(self, "no-such-tar" if entry == "tar" else entry, mounts)
        assert not worker.execute(path, "upgrade", NEW, True)
        upgrade.Upgrade._tool = real
        assert {v[0] for v in versions(deployment).values()} == {OLD}
        assert all(v[1:] == ("running", "healthy") for v in versions(deployment).values()), versions(deployment)
        assert seeds(deployment) == expected, (seeds(deployment), expected)
        say(f"備份失敗後已恢復：{read_progress(path)['message']}")

        # 2. 正常升級
        started = time.monotonic()
        ok = worker.execute(path, "upgrade", NEW, True)
        data = read_progress(path)
        assert ok, json.dumps(data, ensure_ascii=False, indent=1)
        assert {v[0] for v in versions(deployment).values()} == {NEW}, versions(deployment)
        assert seeds(deployment) == expected
        backup = Path(data["backup"])
        for file in backup.iterdir():
            assert file.stat().st_mode & 0o777 == 0o600 and file.stat().st_uid == os.getuid(), file
            text = "" if file.suffix == ".gz" else file.read_text()
            assert "lab-web-secret" not in text and TOKEN not in text, file
        sizes = {file.name: file.stat().st_size for file in sorted(backup.iterdir())}
        say(f"升級成功，{time.monotonic() - started:.0f} 秒：{sizes}")

        # 3. 升級後改變資料，再照退回步驟還原
        digest = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in backup.iterdir()}
        seed(deployment, "after")
        assert seeds(deployment) != expected
        # 最糟的情況：新版部署檔只解壓到一半，docker-compose.yml 是空的，服務還在執行
        (path / "docker-compose.yml").write_text("")
        done = subprocess.run(["bash", str(backup / "restore.sh")], capture_output=True, text=True, check=False, cwd="/")
        assert done.returncode == 0, done.stdout + done.stderr
        problems = deployment.wait_ready(deployment.default_services(), 240, version=OLD)
        assert not problems, problems
        assert seeds(deployment) == expected, seeds(deployment)
        assert digest == {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in backup.iterdir()}
        kept = list(path.glob("data.before-restore-*"))
        assert len(kept) == 1 and (kept[0] / "lab-seed.txt").read_text() == "after"
        say(f"部署檔清空後仍能用 restore.sh 退回 {OLD}，資料與升級前相同")
        assert worker.execute(path, "stop") and not deployment.running_services()
        assert others(project) == before, set(others(project)) ^ set(before)
        say("其他專案的容器與 volume 都沒有變化")
    finally:
        assert deployment.project == project
        subprocess.run(["docker", "compose", "--profile", "*", "down", "-v", "--timeout", "10"], cwd=path, check=False, capture_output=True)
        left = [line for line in run(["docker", "volume", "ls", "-q"]).split() if project in line]
        say(f"已清除測試專案，剩餘 volume：{left}")


with tempfile.TemporaryDirectory(dir=sys.argv[3] if len(sys.argv) > 3 else None) as temp:
    main(Path(temp))
