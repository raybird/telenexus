"""使用者的設定：管理的部署與外觀。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .progress import write_private


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "telenexus-desktop" / "config.json"


def _read() -> dict:
    """內容損壞時當成沒有設定；讀不到時拋出 OSError。"""
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _load() -> dict:
    try:
        return _read()
    except OSError:
        return {}


def _write(data: dict) -> None:
    target = config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_private(target, json.dumps(data, ensure_ascii=False) + "\n")


def load_deployment() -> Path | None:
    path = _load().get("deployment")
    return Path(path) if isinstance(path, str) else None


def save_deployment(path: Path) -> None:
    """其他設定保留。原本的檔案讀不到時直接換掉，否則安裝與更改部署都無法完成。"""
    _write({**_load(), "deployment": str(path.resolve())})


def load_appearance() -> str:
    """system、light 或 dark；沒有設定或看不懂時跟隨系統。"""
    name = _load().get("appearance")
    return name if name in ("light", "dark") else "system"


def save_appearance(name: str) -> None:
    """其他設定保留。讀不到原本的檔案時不寫入，否則會清掉管理的部署。"""
    _write({**_read(), "appearance": name})
