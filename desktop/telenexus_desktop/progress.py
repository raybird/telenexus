"""操作的進度檔與鎖。執行操作的程序寫、視窗讀，所以關閉視窗不影響操作。"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from .shell import OperationError

TITLES = {"start": "啟動服務", "stop": "停止服務", "restart": "重新啟動服務", "upgrade": "升級", "update-app": "更新桌面程式"}


def state_root() -> Path:
    path = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "telenexus-desktop"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def state_dir(deployment: Path) -> Path:
    """同一個部署不論從哪個視窗操作，都用同一個目錄，鎖才有效。"""
    key = hashlib.sha256(str(deployment.resolve()).encode()).hexdigest()[:16]
    path = state_root() / key
    path.mkdir(exist_ok=True, mode=0o700)
    return path


@contextmanager
def operation_lock(deployment: Path):
    """操作期間持有；程序不論怎麼結束，系統都會自動釋放。"""
    with (state_dir(deployment) / "lock").open("w") as file:
        give_up = time.monotonic() + 1
        while True:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as error:
                # 視窗查詢進度時（is_locked）也會短暫占用，所以不能一次就放棄
                if time.monotonic() > give_up:
                    raise OperationError("另一個操作正在進行，請等它完成。") from error
                time.sleep(0.05)
        yield


def is_locked(deployment: Path) -> bool:
    with (state_dir(deployment) / "lock").open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def write_private(path: Path, text: str) -> None:
    """只有自己可讀，而且讀的人不會看到寫到一半的內容。"""
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


class Progress:
    def __init__(self, deployment: Path, operation: str, steps: list[tuple[str, str]], **extra: str) -> None:
        self._path = state_dir(deployment) / "progress.json"
        self.data = {
            "operation": operation,
            "title": TITLES[operation],
            "status": "running",
            "steps": [{"id": key, "title": title, "state": "waiting"} for key, title in steps],
            "message": "",
            "detail": "",
            "started": time.time(),
            **extra,
        }
        self._save()

    def _save(self) -> None:
        write_private(self._path, json.dumps(self.data, ensure_ascii=False))

    def record(self, **values: str) -> None:
        """一定要寫得進去的內容；寫不進去時拋出 OSError。"""
        self.data.update(values)
        self._save()

    def update(self, **values: str) -> None:
        """更新顯示。磁碟滿了寫不進去時略過：進度不能反過來中斷操作或恢復服務。"""
        with suppress(OSError):
            self.record(**values)

    def step(self, key: str) -> None:
        """把目前的步驟標成完成，開始下一個。"""
        for item in self.data["steps"]:
            if item["state"] == "running":
                item.update(state="done", finished=time.time())
            if item["id"] == key:
                item.update(state="running", started=time.time())
        self.update(message="")

    def finish(self, ok: bool, message: str, detail: str = "") -> None:
        for item in self.data["steps"]:
            if item["state"] == "running":
                item.update(state="done" if ok else "failed", finished=time.time())
        self.update(status="succeeded" if ok else "failed", message=message, detail=detail, finished=time.time())


def read_progress(deployment: Path) -> dict | None:
    """最近一次操作的進度。程序不在了卻還寫著進行中，代表操作被中斷。"""
    path = state_dir(deployment) / "progress.json"
    locked = is_locked(deployment)  # 先看鎖再讀檔：剛好在中間結束時，讀到的會是結束後的內容
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data["status"] == "running" and not locked:
        data["status"] = "interrupted"
        if data["operation"] == "update-app":
            data["message"] = "更新在完成前中斷。桌面程式仍可使用，服務沒有受影響，可以再更新一次。"
        else:
            data["message"] = "操作在完成前中斷，例如電腦重新開機。請先確認服務狀態。"
        if data.get("restore"):
            data["message"] += "中斷時正在套用新版本，服務不正常的話，可以在終端機執行畫面上的命令退回。"
    return data
