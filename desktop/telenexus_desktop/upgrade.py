"""升級：先下載，停止服務後備份，備份確認可讀才套用新版，最後核對健康與版本。"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
from datetime import datetime
from pathlib import Path

from . import releases
from .deployment import COMPOSE_FILE, IMAGE, OVERRIDE_FILES, SERVICE_NAMES, Deployment, image_version
from .progress import Progress, write_private
from .shell import OperationError, Redactor, clean_env, run

STEPS = [
    ("check", "檢查部署與版本"),
    ("download", "下載新版本"),
    ("idle", "等待執行中的工作結束"),
    ("stop", "停止服務"),
    ("backup", "備份設定與資料"),
    ("verify", "檢查備份可以讀取"),
    ("install", "套用新版本"),
    ("health", "確認服務健康與版本"),
]
HEALTH_TIMEOUT = 420.0
RESUME_TIMEOUT = 180.0
IDLE_TIMEOUT = 1800.0
IDLE_POLL = 10.0
SPACE_MARGIN = 512 * 1024 * 1024

# 部署目錄裡要備份的項目。workspace/ 升級時不會被覆蓋，不列入。
REQUIRED_FILES = (COMPOSE_FILE, ".env", "ai-config.yaml", "data")
OPTIONAL_FILES = (*OVERRIDE_FILES, "skills", "bot")
# Compose 檔裡的 volume 名稱。tunnel_key 每次啟動都重新產生，不備份。
REQUIRED_VOLUMES = ("memoria_data", "opencode_auth", "opencode_config")


class Upgrade:
    def __init__(self, deployment: Deployment, target: str, *, interrupt_work: bool, progress: Progress) -> None:
        self.deployment = deployment
        self.target = target
        self.interrupt_work = interrupt_work
        self.progress = progress
        self.redact = Redactor(deployment.path / ".env")
        self.was_running: list[str] = []
        self.backup: Path | None = None
        self.current = ""
        self.volumes: dict[str, str] = {}
        self._log: list[str] = []

    # --- 流程 -------------------------------------------------------------

    def execute(self) -> None:
        with tempfile.TemporaryDirectory(prefix="telenexus-upgrade-") as temp:
            touched = False  # 服務停過了
            try:
                self._step("check")
                self._check()
                self._step("download")
                bundle = self._download(Path(temp))
                self._step("idle")
                self._wait_idle()
                self._step("stop")
                self.was_running = self.deployment.running_services()
                touched = True
                self.deployment.stop(self.was_running)
                self._step("backup")
                self._create_backup()
                self._step("verify")
                self._verify_backup()
            except BaseException as error:
                # 到這裡為止部署檔都沒有動過，把服務恢復成原本的樣子就好
                self._fail_before_install(error, touched)
                raise
            self._step("install")
            before = self._deployment_digest()
            try:
                self._install(bundle)
            except OperationError as error:
                if self._deployment_digest() == before:
                    self._fail_before_install(error, touched)
                    raise
                raise self._failed_after_install("套用新版本時失敗。", error.detail) from error
            self._step("health")
            self._confirm()

    def _step(self, key: str) -> None:
        self.progress.step(key)
        self.log(dict(STEPS)[key])

    def log(self, text: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {self.redact(text)}"
        self._log.append(line)
        if self.backup:
            write_private(self.backup / "upgrade.log", "\n".join(self._log) + "\n")

    def _fail_before_install(self, error: BaseException, touched: bool) -> None:
        self.log(f"失敗，沒有升級：{error}")
        if isinstance(error, OperationError) and error.detail:
            self.log(error.detail)
        if not touched:
            return
        note = "服務已恢復成升級前的狀態。"
        try:
            self.deployment.resume(self.was_running)
            problems = self.deployment.wait_ready(self.was_running, RESUME_TIMEOUT)
            if problems:
                note = f"已重新啟動原本的服務，但還沒完全正常：{'；'.join(problems)}"
        except OperationError as resume_error:
            note = f"重新啟動原本的服務也失敗了，請按「啟動」再試一次。{resume_error.message}"
        self.log(note)
        if isinstance(error, OperationError):
            error.message = f"{error.message}沒有升級，{note}"

    # --- 1 檢查 -----------------------------------------------------------

    def _check(self) -> None:
        self.deployment.check()
        config = self.deployment.config()
        self.current = image_version(config) or ""
        if not self.current:
            raise OperationError("看不出目前安裝的版本，不能用這個程式升級。")
        if releases.version_key(self.target) <= releases.version_key(self.current):
            raise OperationError(f"目前已經是 {self.current}，不需要升級到 {self.target}。")
        self.progress.update(from_version=self.current, to_version=self.target)
        self._check_files(config)
        self._check_volumes(config)

    def _check_files(self, config: dict) -> None:
        root = self.deployment.path
        missing = [name for name in REQUIRED_FILES if not (root / name).exists()]
        if missing:
            raise OperationError(f"部署目錄缺少 {'、'.join(missing)}，無法完整備份。")
        links = [name for name in (*REQUIRED_FILES, *OPTIONAL_FILES) if (root / name).is_symlink()]
        mounts = {m["target"]: m["source"] for m in config["services"]["telenexus"].get("volumes", []) if m["type"] == "bind"}
        data = mounts.get("/app/data")
        if links or not data or Path(data).resolve() != (root / "data").resolve():
            raise OperationError(
                "這個部署把資料或設定放在其他位置，這個程式無法確定備份完整。請改用終端機升級。",
                f"符號連結：{'、'.join(links) or '無'}；/app/data 的來源：{data}",
            )

    def _check_volumes(self, config: dict) -> None:
        declared = config.get("volumes") or {}
        self.volumes = {key: declared[key]["name"] for key in REQUIRED_VOLUMES if key in declared}
        if len(self.volumes) != len(REQUIRED_VOLUMES):
            raise OperationError("部署檔沒有預期的 volume，無法完整備份。", str(sorted(declared)))
        # 設定裡的名稱要和容器實際掛著的一致，否則會備份到另一個（可能是空的）volume
        used = {name for box in self.deployment.containers() for name in box.volumes.values()}
        for name in self.volumes.values():
            if used and name not in used:
                raise OperationError(f"現有的容器沒有使用 volume {name}，無法確定要備份哪一個。")
            try:
                run(["docker", "volume", "inspect", name], timeout=20)
            except OperationError as error:
                raise OperationError(f"找不到 volume {name}，無法完整備份。", error.detail) from error

    # --- 2 下載 -----------------------------------------------------------

    def _download(self, temp: Path) -> Path:
        bundle = releases.download_bundle(self.target, temp)
        files = [bundle / COMPOSE_FILE]
        files += [self.deployment.path / name for name in OVERRIDE_FILES if (self.deployment.path / name).exists()]
        # 停止服務之前就先確認新版設定搭配現有的 .env 與 override 可以解析
        config = self.deployment.config(files)
        if config["name"] != self.deployment.project:
            raise OperationError("新版的 Compose 專案名稱和現在不同，無法用這個程式升級。")
        images = sorted({item["image"] for item in config["services"].values() if "image" in item})
        if image_version(config) != self.target:
            raise OperationError("docker-compose.override.yml 指定了別的 TeleNexus 映像，請先移除再升級。")
        absent = [image for image in images if not self._has_image(image)]
        self._check_space(absent)
        for number, image in enumerate(absent, 1):
            self.progress.update(message=f"下載映像 {number}／{len(absent)}，可能需要幾分鐘到半小時。服務照常執行。")
            self.log(f"下載 {image}")
            run(["docker", "pull", "--quiet", image], timeout=3 * 3600)
        return bundle

    @staticmethod
    def _has_image(image: str) -> bool:
        try:
            run(["docker", "image", "inspect", "--format", "{{.Id}}", image], timeout=20)
            return True
        except OperationError:
            return False

    def _check_space(self, absent: list[str]) -> None:
        """以現在的映像大小估計新映像，加上資料未壓縮的大小；寧可多估。"""
        config = self.deployment.config()
        current = {item["image"] for item in config["services"].values() if "image" in item}
        images = 0
        if absent:
            for image in current:
                if self._has_image(image):
                    images += int(run(["docker", "image", "inspect", "--format", "{{.Size}}", image], timeout=20))
            images = images * 3 // 2
        data = sum(self._size(["-v", f"{name}:/from:ro"]) for name in self.volumes.values())
        for name in (*REQUIRED_FILES, *OPTIONAL_FILES):
            if (self.deployment.path / name).exists():
                data += self._size(["-v", f"{self.deployment.path / name}:/from:ro"])

        docker_root = Path(run(["docker", "info", "--format", "{{.DockerRootDir}}"], timeout=20).strip())
        while not docker_root.exists():  # 沒有權限看到子目錄時，往上找同一個檔案系統
            docker_root = docker_root.parent
        backup_free = shutil.disk_usage(self.deployment.path).free
        image_free = shutil.disk_usage(docker_root).free
        same_disk = os.stat(docker_root).st_dev == os.stat(self.deployment.path).st_dev
        needs = [(images + data, backup_free)] if same_disk else [(data, backup_free), (images, image_free)]
        for need, free in needs:
            if free < need + SPACE_MARGIN:
                raise OperationError(
                    f"磁碟空間不足：估計需要 {_gib(need + SPACE_MARGIN)}，目前剩下 {_gib(free)}。請先清出空間。"
                )

    @property
    def _tool_image(self) -> str:
        return f"{IMAGE}:{self.current}"

    def _tool(self, entrypoint: str, mounts: list[str]) -> list[str]:
        """用目前版本的映像讀取 volume：root 才讀得到全部檔案，而且只能讀、沒有網路。"""
        return [
            "docker", "run", "--rm", "--network", "none", "--user", "0:0", "--read-only", "--cap-drop", "ALL",
            "--cap-add", "DAC_OVERRIDE", *mounts, "--entrypoint", entrypoint, self._tool_image,
        ]  # fmt: skip

    def _size(self, mounts: list[str]) -> int:
        return int(run([*self._tool("du", mounts), "-sb", "/from"], timeout=600).split()[0])

    # --- 3 等待工作 --------------------------------------------------------

    def _wait_idle(self) -> None:
        """下載可能很久，期間會有新的工作開始。使用者沒有同意中斷時，等到空檔才停止服務。"""
        if self.interrupt_work:
            return
        deadline = time.monotonic() + IDLE_TIMEOUT
        while True:
            work = self.deployment.work()
            if work.known and not work.busy:
                return
            if time.monotonic() >= deadline:
                reason = "一直有工作在執行" if work.known else "無法判斷有沒有工作在執行"
                raise OperationError(f"{reason}，所以沒有停止服務，也沒有升級。請稍後再試。")
            self.progress.update(message="聊天或排程的工作正在執行，結束後會自動繼續。")
            time.sleep(IDLE_POLL)

    # --- 4 備份 -----------------------------------------------------------

    def _create_backup(self) -> None:
        base = self.deployment.path / "backups"
        base.mkdir(mode=0o700, exist_ok=True)
        # mkdir 遇到同名會失敗，所以不可能寫進既有的備份
        backup = base / f"{datetime.now():%Y%m%d-%H%M%S}-{self.current}-to-{self.target}"
        backup.mkdir(mode=0o700)
        self.backup = backup
        self.progress.update(backup=str(backup), log=str(backup / "upgrade.log"))

        names = [name for name in (*REQUIRED_FILES, *OPTIONAL_FILES) if (self.deployment.path / name).exists()]
        mounts = [part for name in names for part in ("-v", f"{self.deployment.path / name}:/from/{name}:ro")]
        self._archive("files.tar.gz", mounts, names)
        for key, name in self.volumes.items():
            self._archive(f"{key}.tar.gz", ["-v", f"{name}:/from:ro"], ["."])
        write_private(backup / "restore.sh", self._restore_script())

    def _archive(self, filename: str, mounts: list[str], names: list[str]) -> None:
        self.progress.update(message=f"備份 {filename}")
        path = self.backup / filename
        # 檔案由這個程序建立，一開始就只有自己可讀，也不會有 root 擁有的備份檔
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as output:
            command = [*self._tool("tar", mounts), "--numeric-owner", "-C", "/from", "-czf", "-", "--", *names]
            try:
                done = subprocess.run(
                    command, env=clean_env(), stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.PIPE,
                    timeout=3600, check=False,
                )  # fmt: skip
            except (OSError, subprocess.SubprocessError) as error:
                raise OperationError(f"備份 {filename} 失敗。", str(error)) from error
            output.flush()
            os.fsync(output.fileno())
        if done.returncode != 0:
            raise OperationError(f"備份 {filename} 失敗。", done.stderr.decode(errors="replace")[-2000:])
        self.log(f"已備份 {filename}（{path.stat().st_size} bytes）")

    def _verify_backup(self) -> None:
        """從頭到尾讀過每一份備份，並確認必要的內容在裡面。"""
        summary = {}
        for path in sorted(self.backup.glob("*.tar.gz")):
            names = set()
            try:
                with tarfile.open(path, "r:gz") as tar:
                    for member in tar:
                        names.add(member.name.removeprefix("./").split("/")[0])
                        if member.isfile():
                            source = tar.extractfile(member)
                            while source.read(1 << 20):
                                pass
            except (OSError, EOFError, tarfile.TarError, ValueError) as error:
                raise OperationError(f"備份檔 {path.name} 無法讀取。", str(error)) from error
            if path.name == "files.tar.gz":
                missing = [name for name in REQUIRED_FILES if name not in names]
                if missing:
                    raise OperationError(f"備份檔裡沒有 {'、'.join(missing)}。")
            digest = hashlib.sha256()
            with path.open("rb") as file:
                while chunk := file.read(1 << 20):
                    digest.update(chunk)
            summary[path.name] = {"bytes": path.stat().st_size, "sha256": digest.hexdigest()}
        if len(summary) != len(REQUIRED_VOLUMES) + 1:
            raise OperationError("備份檔的數量不對。", str(sorted(summary)))
        manifest = {
            "created": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": self.current,
            "to": self.target,
            "project": self.deployment.project,
            "running_services": self.was_running,
            "volumes": self.volumes,
            "files": summary,
        }
        write_private(self.backup / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        self.log("備份檢查通過")

    def _restore_script(self) -> str:
        q = shlex.quote
        lines = [
            "#!/usr/bin/env bash",
            f"# 退回 {self.current}：把部署檔、data/ 與 Memoria、OpenCode 的資料還原成升級前的內容。",
            f"# 升級到 {self.target} 之後新增的對話、記憶與排程會消失。現在的 data/ 會改名保留，volume 的內容會被取代。",
            "# 使用方式：bash restore.sh",
            "set -euo pipefail",
            f"DEPLOY={q(str(self.deployment.path))}",
            'BACKUP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
            f"IMAGE={q(self._tool_image)}",
            "",
            'cd "$BACKUP"',
            "for file in files memoria_data opencode_auth opencode_config; do gzip -t \"$file.tar.gz\"; done",
            'docker image inspect "$IMAGE" >/dev/null 2>&1 || docker pull "$IMAGE"',
            "",
            'cd "$DEPLOY"',
            "docker compose --profile '*' stop",
            'STAMP="$(date +%Y%m%d-%H%M%S)"',
            'mv data "data.before-restore-$STAMP"',
            "rm -rf skills",
            'tar -xzf "$BACKUP/files.tar.gz" --no-same-owner',
        ]
        for key, name in self.volumes.items():
            lines.append(
                f"docker run --rm -i --network none --user 0:0 -v {q(name)}:/to --entrypoint sh \"$IMAGE\" "
                f"-c 'find /to -mindepth 1 -delete && tar -xzf - --numeric-owner -C /to' < \"$BACKUP/{key}.tar.gz\""
            )
        lines += [
            f"docker compose --profile '*' up -d --force-recreate {' '.join(map(q, self.was_running))}".rstrip()
            if self.was_running
            else "docker compose create --force-recreate",
            "docker compose ps",
            f'echo "已退回 {self.current}。升級後的 data/ 保留在 data.before-restore-$STAMP。"',
            "",
        ]
        return "\n".join(lines)

    # --- 5 套用 -----------------------------------------------------------

    def _deployment_digest(self) -> str:
        """install.sh 會改動的部署檔；用來判斷它失敗時有沒有動到部署。"""
        digest = hashlib.sha256()
        for name in (COMPOSE_FILE, ".env", "skills", "bot"):
            path = self.deployment.path / name
            for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
                digest.update(str(file).encode())
                if file.is_file():
                    digest.update(file.read_bytes())
        return digest.hexdigest()

    def _install(self, bundle: Path) -> None:
        # 新的 session 沒有控制終端機，install.sh 會採用升級的預設答案（繼續）
        command = ["bash", str(bundle / "scripts" / "install.sh"), "--upgrade", "--version", self.target]
        with subprocess.Popen(
            command, cwd=self.deployment.path, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, start_new_session=True, umask=0o022,
        ) as process:  # fmt: skip
            output = process.stdout.read().decode(errors="replace")
        self.log(output)
        if process.returncode != 0:
            raise OperationError("安裝程式執行失敗。", self.redact(output)[-2000:])

    # --- 6 確認 -----------------------------------------------------------

    def _confirm(self) -> None:
        self.deployment = Deployment(self.deployment.path)
        services = self.deployment.default_services()
        extra = [name for name in self.was_running if name not in services and name in SERVICE_NAMES]
        try:
            if extra:  # 選用服務不會跟著 install.sh 重建，原本有開的要一起換到新版
                self.deployment.compose("up", "-d", "--no-deps", *extra, timeout=600)
            problems = self.deployment.wait_ready([*services, *extra], HEALTH_TIMEOUT, version=self.target)
            detail = self.deployment.recent_logs([*services, *extra]) if problems else ""
            if not problems:
                reported = self._reported_version()
                if reported != self.target:
                    problems = [f"主服務回報的版本是 {reported}"]
        except OperationError as error:
            raise self._failed_after_install("確認新版本時失敗。", f"{error.message}\n{error.detail}") from error
        if problems:
            raise self._failed_after_install(f"新版本沒有正常執行：{'；'.join(problems)}。", detail)
        self.log(f"升級完成：{self.current} → {self.target}")

    def _reported_version(self) -> str:
        script = "console.log('v'+JSON.parse(require('fs').readFileSync('/app/package.json','utf8')).version)"
        return self.deployment.compose("exec", "-T", "telenexus", "node", "-e", script, timeout=30).strip()

    def _failed_after_install(self, message: str, detail: str) -> OperationError:
        command = f"bash {shlex.quote(str(self.backup / 'restore.sh'))}"
        self.log(f"{message}\n{detail}")
        self.progress.update(restore=command)
        return OperationError(
            f"{message}沒有自動退回，資料也沒有被覆寫。要退回 {self.current}，請在終端機執行畫面上的命令。",
            self.redact(detail),
        )


def _gib(size: int) -> str:
    return f"{size / 1024**3:.1f} GB"
