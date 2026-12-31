"""一個 TeleNexus 部署目錄的狀態查詢與啟停。"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .shell import OperationError, run, secret_values

IMAGE = "ghcr.io/raybird/telenexus"
INSTALL_COMMAND = (
    "curl -fsSL https://github.com/raybird/telenexus/releases/latest/download/install-desktop.sh | bash -s -- 部署資料夾"
)
COMPOSE_FILE = "docker-compose.yml"
OVERRIDE_FILES = ("docker-compose.override.yml", "docker-compose.override.yaml")
POLL_SECONDS = 2.0
VERSION_TAG = re.compile(r"^v\d+\.\d+\.\d+$")

SERVICE_NAMES = {
    "telenexus": "主服務",
    "agent-runner": "AI 執行",
    "memoria": "長期記憶",
    "tunnel-manager": "模型面板通道",
    "memoria-ui": "記憶瀏覽介面",
}

# 服務端健康檢查的失敗種類（signature 冒號前的部分）；沒列出的都是「沒有回應」
MODEL_PROBLEMS = {"quota-exhausted": "額度用完", "rate-limited": "使用量受限", "client-outdated": "服務需要更新"}


class Problem(OperationError):
    """無法操作這個部署。`hint` 說明怎麼處理。"""

    def __init__(self, kind: str, message: str, hint: str, detail: str = "") -> None:
        super().__init__(message, detail)
        self.kind = kind
        self.hint = hint


@dataclass(frozen=True)
class Container:
    id: str
    service: str
    state: str
    health: str
    image: str
    working_dir: str
    volumes: dict[str, str]  # 掛載位置 → volume 名稱
    started: float | None = None  # 這次開始執行的時間

    @property
    def running(self) -> bool:
        return self.state in ("running", "restarting", "paused")

    @property
    def ready(self) -> bool:
        """正在執行，而且健康檢查通過（沒有健康檢查的服務只看執行中）。"""
        return self.state == "running" and self.health in ("healthy", "none")


@dataclass(frozen=True)
class Service:
    name: str
    container: Container | None

    @property
    def title(self) -> str:
        return SERVICE_NAMES.get(self.name, self.name)

    @property
    def summary(self) -> str:
        box = self.container
        if box is None:
            return "尚未建立"
        if box.state == "running":
            return {"healthy": "正常", "none": "執行中", "starting": "啟動中"}.get(box.health, "異常")
        return {"restarting": "反覆重新啟動", "paused": "已暫停", "created": "尚未啟動"}.get(box.state, "已停止")


@dataclass(frozen=True)
class Status:
    version: str | None
    services: list[Service]

    @property
    def overall(self) -> str:
        boxes = [service.container for service in self.services]
        if not any(box and box.running for box in boxes):
            return "stopped"
        if all(box and box.ready for box in boxes):
            return "running"
        if all(box and box.state == "running" and box.health != "unhealthy" for box in boxes):
            return "starting"
        return "partial"

    @property
    def started(self) -> float | None:
        """全部服務都在執行是從什麼時候開始的；有一個讀不到就不猜。"""
        times = [service.container.started if service.container else None for service in self.services]
        return max(times) if times and None not in times else None


@dataclass(frozen=True)
class Work:
    """執行中與排隊中的工作數；known 為 False 時代表無法判斷。"""

    known: bool
    running: int = 0
    pending: int = 0

    @property
    def busy(self) -> bool:
        return self.running + self.pending > 0


# 兩個查詢都只在容器裡看得到，不對主機開放。舊版沒有這些數字，會得到「無法判斷」。
_QUEUE_QUERY = (
    "fetch('http://127.0.0.1:3041/activity',{signal:AbortSignal.timeout(4000)}).then(r=>r.json())"
    ".then(j=>console.log(JSON.stringify([j.running,j.pending]))).catch(()=>process.exit(1))"
)
_RUNNER_QUERY = (
    "fetch('http://127.0.0.1:8787/health',{signal:AbortSignal.timeout(4000)}).then(r=>r.json())"
    ".then(j=>console.log(JSON.stringify([j.activeRuns,0]))).catch(()=>process.exit(1))"
)


@dataclass
class Deployment:
    path: Path
    _project: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.path = Path(self.path)

    # --- 前置檢查 ---------------------------------------------------------

    def check_directory(self) -> None:
        """確認目錄是用安裝程式建立的 TeleNexus 部署；不需要 Docker。"""
        compose = self.path / COMPOSE_FILE
        try:  # 不用 is_file()：沒有權限時，有些 Python 版本會說檔案不存在
            text = compose.read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError) as error:
            raise Problem(
                "missing", f"找不到部署目錄：{self.path}",
                f"資料夾移動過的話，在終端機執行下面的命令，最後改成新的位置：\n{INSTALL_COMMAND}",
            ) from error  # fmt: skip
        except OSError as error:
            raise Problem(
                "unreadable", f"沒有權限讀取部署目錄：{self.path}", "請用安裝 TeleNexus 的那個使用者執行。", str(error)
            ) from error
        if not re.search(rf"^\s*image:\s*[\"']?{re.escape(IMAGE)}[:@]", text, re.MULTILINE):
            raise Problem(
                "not-telenexus", f"這個資料夾不是用安裝程式建立的 TeleNexus 部署：{self.path}",
                f"從原始碼建置的版本不能用這個程式管理。要管理別的部署，請在終端機執行，最後改成它的位置：\n{INSTALL_COMMAND}",
            )  # fmt: skip

    def check(self) -> None:
        """確認目錄正確、Docker 可用，而且同名專案的容器屬於這個目錄。"""
        self.check_directory()
        try:
            run(["docker", "version", "--format", "{{.Server.Version}}"], timeout=15)
            run(["docker", "compose", "version"], timeout=15)
        except OperationError as error:
            raise _docker_problem(error) from error
        for box in self.containers():
            if Path(box.working_dir).resolve() != self.path.resolve():
                raise Problem(
                    "conflict", "另一個資料夾的服務使用相同的 Compose 專案名稱，為了避免操作到它，已停止操作。",
                    f"那些服務屬於 {box.working_dir}。請把其中一個資料夾改名，或在 .env 設定不同的 COMPOSE_PROJECT_NAME。",
                )  # fmt: skip

    # --- Docker 查詢 ------------------------------------------------------

    def compose(self, *args: str, timeout: float = 120, files: list[Path] | None = None) -> str:
        """在部署目錄執行 docker compose；`files` 指定時改用那些 Compose 檔。"""
        command = ["docker", "compose", "--project-directory", str(self.path), "--profile", "*"]
        for file in files or []:
            command += ["-f", str(file)]
        return run([*command, *args], cwd=self.path, timeout=timeout)

    def config(self, files: list[Path] | None = None) -> dict:
        """展開後的 Compose 設定。含有 token，不可以寫進紀錄。"""
        return json.loads(self.compose("config", "--format", "json", files=files))

    @property
    def project(self) -> str:
        if self._project is None:
            self._project = self.config()["name"]
        return self._project

    def containers(self) -> list[Container]:
        listed = run(
            ["docker", "ps", "-aq", "--no-trunc", "--filter", f"label=com.docker.compose.project={self.project}"],
            timeout=20,
        ).split()
        if not listed:
            return []
        boxes = []
        for item in json.loads(run(["docker", "inspect", *listed], timeout=20)):
            labels = item["Config"].get("Labels") or {}
            if labels.get("com.docker.compose.oneoff") == "True":
                continue
            state = item["State"]
            boxes.append(
                Container(
                    id=item["Id"],
                    service=labels.get("com.docker.compose.service", ""),
                    state=state["Status"],
                    health=(state.get("Health") or {}).get("Status", "none"),
                    image=item["Config"]["Image"],
                    working_dir=labels.get("com.docker.compose.project.working_dir", ""),
                    volumes={m["Destination"]: m["Name"] for m in item.get("Mounts", []) if m.get("Type") == "volume"},
                    started=_timestamp(state.get("StartedAt", "")) if state["Status"] == "running" else None,
                )
            )
        return boxes

    def status(self) -> Status:
        config = self.config()
        boxes = {box.service: box for box in self.containers()}
        names = [name for name, item in config["services"].items() if not item.get("profiles") or name in boxes]
        order = list(SERVICE_NAMES)
        names.sort(key=lambda name: (order.index(name) if name in order else len(order), name))
        return Status(image_version(config), [Service(name, boxes.get(name)) for name in names])

    def running_containers(self) -> list[Container]:
        return [box for box in self.containers() if box.running]

    def running_services(self) -> list[str]:
        return sorted(box.service for box in self.running_containers())

    def work(self) -> Work:
        """有沒有聊天或排程的工作在執行。任何一邊讀不到就是無法判斷，除非另一邊已經確定有工作。"""
        running = set(self.running_services())
        results = []
        for service, query in (("telenexus", _QUEUE_QUERY), ("agent-runner", _RUNNER_QUERY)):
            if service not in running:
                continue
            try:
                output = self.compose("exec", "-T", service, "node", "-e", query, timeout=20)
                active, pending = json.loads(output)
                results.append((int(active), int(pending)))
            except (OperationError, ValueError, TypeError):
                results.append(None)
        known = [item for item in results if item is not None]
        # 同一件工作會同時出現在佇列與 runner，所以取大的，不相加
        active = max((item[0] for item in known), default=0)
        pending = max((item[1] for item in known), default=0)
        return Work(known=None not in results or active + pending > 0, running=active, pending=pending)

    def model(self) -> str:
        """實際使用的模型，順序和服務端的 describeAiConfigModel() 相同：override 優先。沒有設定時是空字串。

        只認得寫在一行的 `model: 值`，也就是 /set_model 與範例檔的格式；標準函式庫沒有 YAML。
        """
        for name in ("data/ai-config.override.yaml", "ai-config.yaml"):
            try:
                text = (self.path / name).read_text(encoding="utf-8")
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as error:
                raise OperationError(f"無法讀取 {name}。", str(error)) from error
            found = re.search(r"""^model:[ \t]*(?:"([^"\n]*)"|'([^'\n]*)'|([^\s#][^\n]*?))[ \t]*(?:[ \t]#.*)?$""", text, re.MULTILINE)
            model = next((value for value in found.groups() if value), "").strip() if found else ""
            if model and not (found[3] and model.lower() in ("null", "~")):
                return model
        return ""

    def model_problem(self, model: str) -> tuple[str, datetime] | None:
        """服務端上次檢查這個模型失敗時，回傳說明與開始的時間。讀不到或測的是別的模型就不提示。"""
        try:
            state = json.loads((self.path / "data/model-health-state.json").read_text(encoding="utf-8"))
            if state["status"] != "failing" or state["model"] != model:
                return None
            kind = str(state.get("signature")).split(":")[0]
            return MODEL_PROBLEMS.get(kind, "沒有回應"), datetime.fromtimestamp(state["since"] / 1000)
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            return None

    def secrets(self) -> set[str]:
        """服務實際拿到的密碼，包含寫在 Compose 檔而不在 .env 的。"""
        found = set()
        for service in self.config()["services"].values():
            environment = service.get("environment") or {}
            # Compose 輸出設定時把 $ 寫成 $$，服務拿到的是 $
            found |= secret_values({key: value.replace("$$", "$") if isinstance(value, str) else value for key, value in environment.items()})
        return found

    def console_url(self) -> str:
        service = self.config()["services"]["telenexus"]
        ports = service.get("ports") or []
        if str((service.get("environment") or {}).get("WEB_ENABLED", "true")).lower() in ("false", "0", "no", "off"):
            raise OperationError("Web Console 已在 .env 關閉（WEB_ENABLED）。")
        if not ports:
            raise OperationError("這個部署沒有對主機開放 Web Console。")
        host = ports[0].get("host_ip") or "localhost"
        if host in ("0.0.0.0", "::") or host.startswith("127."):
            host = "localhost"
        return f"http://{f'[{host}]' if ':' in host else host}:{ports[0]['published']}/"

    # --- 啟停 -------------------------------------------------------------

    def start(self) -> list[str]:
        """啟動狀態頁列出的服務，包含開過的選用服務；回傳服務名稱。"""
        services = self.status().services
        names = [service.name for service in services]
        # 還有服務在執行時不重建它們，否則設定改過的容器會被換掉，執行中的工作跟著中斷
        busy = any(service.container and service.container.running for service in services)
        self.compose("up", "-d", *(["--no-recreate"] if busy else []), *names, timeout=1800)
        return names

    def stop(self, boxes: list[Container] | None = None) -> None:
        """停止指定的容器；省略時是狀態頁列出的服務。直接用容器 ID，不受 Compose 檔的內容影響。"""
        if boxes is None:
            boxes = [service.container for service in self.status().services if service.container]
        targets = {box.id for box in boxes if box.running}
        if targets:
            run(["docker", "stop", *sorted(targets)], timeout=300)
        left = [box.service for box in self.running_containers() if box.id in targets]
        if left:
            raise OperationError(f"服務沒有停止：{'、'.join(left)}")

    def resume(self, boxes: list[Container]) -> None:
        """讓原本就存在的容器恢復執行，不重建。"""
        if boxes:
            run(["docker", "start", *(box.id for box in boxes)], timeout=300)

    def default_services(self) -> list[str]:
        return [name for name, item in self.config()["services"].items() if not item.get("profiles")]

    def wait_ready(self, services: list[str], timeout: float, version: str | None = None) -> list[str]:
        """等到指定的服務都正常（以及版本相符）；逾時回傳還有問題的說明，成功回傳空清單。"""
        deadline = time.monotonic() + timeout
        while True:
            boxes = {box.service: box for box in self.containers()}
            problems = []
            for name in services:
                service = Service(name, boxes.get(name))
                if not (service.container and service.container.ready):
                    problems.append(f"{service.title}：{service.summary}")
                elif version and name in SERVICE_NAMES and service.container.image.rpartition(":")[2] != version:
                    problems.append(f"{service.title}：版本是 {service.container.image.rpartition(':')[2]}")
            if not problems or time.monotonic() >= deadline:
                return problems
            time.sleep(POLL_SECONDS)

    def recent_logs(self, services: list[str]) -> str:
        try:
            return self.compose("logs", "--no-color", "--tail", "20", *services, timeout=30)
        except OperationError as error:
            return error.detail


def _timestamp(text: str) -> float | None:
    """Docker 的時間有九位小數，datetime 只收六位；沒啟動過是 0001 年。"""
    try:
        moment = datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.timestamp() if moment.year > 2000 and moment.tzinfo else None


def deployment_directories() -> list[Path]:
    """有主服務容器的資料夾，包含已停止的；還沒確認是不是可以管理的部署。"""
    try:
        listed = run(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.service=telenexus"], timeout=20).split()
        items = json.loads(run(["docker", "inspect", *listed], timeout=20)) if listed else []
    except OperationError as error:
        raise _docker_problem(error) from error
    labels = [(item["Config"].get("Labels") or {}).get("com.docker.compose.project.working_dir") for item in items]
    return [Path(directory) for directory in dict.fromkeys(labels) if directory]


def image_version(config: dict) -> str | None:
    """Compose 檔釘住的 TeleNexus 版本；不是 vX.Y.Z 時回傳 None。"""
    image = config["services"].get("telenexus", {}).get("image", "")
    repository, _, tag = image.rpartition(":")
    return tag if repository == IMAGE and VERSION_TAG.match(tag) else None


def _docker_problem(error: OperationError) -> Problem:
    text = f"{error.message}\n{error.detail}".lower()
    if "找不到命令" in error.message:
        return Problem("no-docker", "這台電腦沒有安裝 Docker。", "請先安裝 Docker Engine 與 Compose 外掛。")
    if "permission denied" in text:
        return Problem(
            "permission", "目前的使用者沒有使用 Docker 的權限。",
            "在終端機執行 sudo usermod -aG docker $USER，登出後再登入。", error.detail,
        )  # fmt: skip
    if "is not a docker command" in text or "unknown command" in text or "compose" in error.message:
        return Problem(
            "no-compose", "沒有安裝 Docker Compose 外掛。", "請安裝 docker-compose-plugin。", error.detail
        )
    return Problem(
        "not-running", "連不到 Docker。", "Docker 可能沒有啟動，請在終端機執行 sudo systemctl start docker。", error.detail
    )
