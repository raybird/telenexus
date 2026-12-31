"""安裝時記下的部署目錄。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .progress import write_private


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "telenexus-desktop" / "config.json"


def load_deployment() -> Path | None:
    try:
        return Path(json.loads(config_path().read_text(encoding="utf-8"))["deployment"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_deployment(path: Path) -> None:
    target = config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_private(target, json.dumps({"deployment": str(path.resolve())}, ensure_ascii=False) + "\n")
