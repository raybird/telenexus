"""升級時建立的備份清單。只讀取，不更動也不刪除。"""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .shell import OperationError

_NAME = re.compile(r"^(\d{8}-\d{6})-(v\d+\.\d+\.\d+)-to-(v\d+\.\d+\.\d+)$")


@dataclass(frozen=True)
class Backup:
    path: Path
    created: datetime
    from_version: str
    to_version: str
    size: int | None  # None 是讀不到內容，例如沒有權限
    complete: bool  # 檔案都在，而且大小和建立時檢查過的相同

    @property
    def restore_command(self) -> str:
        return f"bash {shlex.quote(str(self.path / 'restore.sh'))}"


def list_backups(deployment: Path) -> list[Backup]:
    """新的在前。資料夾裡其他的檔案（例如自己放的）不列出來。"""
    try:
        folders = [path for path in (deployment / "backups").iterdir() if _created(path) and path.is_dir()]
    except FileNotFoundError:
        return []
    except OSError as error:
        raise OperationError("無法讀取備份資料夾。", str(error)) from error
    return sorted(filter(None, map(_read, folders)), key=lambda backup: backup.created, reverse=True)


def _created(path: Path) -> datetime | None:
    found = _NAME.match(path.name)
    try:
        return datetime.strptime(found[1], "%Y%m%d-%H%M%S") if found else None
    except ValueError:
        return None


def _read(path: Path) -> Backup | None:
    """一份讀不到時不影響其他的；剛好被移走時是 None。"""
    _stamp, before, after = _NAME.match(path.name).groups()
    try:
        sizes = {item.name: item.stat().st_size for item in path.iterdir() if item.is_file()}
    except FileNotFoundError:
        return None
    except OSError:
        return Backup(path, _created(path), before, after, None, False)
    try:
        manifest = (path / "manifest.json").read_text(encoding="utf-8")
    except PermissionError:
        return Backup(path, _created(path), before, after, None, False)
    except (OSError, ValueError):
        manifest = ""
    try:
        files = json.loads(manifest)["files"]
        # 只比大小：每次開啟都重算 SHA-256 太慢，內容由 restore.sh 在更動任何東西之前檢查
        complete = bool(files) and "restore.sh" in sizes and all(sizes.get(name) == info["bytes"] for name, info in files.items())
    except (ValueError, KeyError, TypeError, AttributeError):
        complete = False
    return Backup(path, _created(path), before, after, sum(sizes.values()), complete)
