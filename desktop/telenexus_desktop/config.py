"""使用者的設定：管理的部署與外觀。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .progress import write_private


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "telenexus-desktop" / "config.json"


def _load() -> dict:
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(**changes: str) -> None:
    """只改指定的項目，其他設定保留。"""
    target = config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_private(target, json.dumps({**_load(), **changes}, ensure_ascii=False) + "\n")


def load_deployment() -> Path | None:
    path = _load().get("deployment")
    return Path(path) if isinstance(path, str) else None


def save_deployment(path: Path) -> None:
    save(deployment=str(path.resolve()))


def load_appearance() -> str:
    """system、light 或 dark；沒有設定或看不懂時跟隨系統。"""
    name = _load().get("appearance")
    return name if name in ("light", "dark") else "system"
