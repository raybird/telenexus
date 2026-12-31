"""從視窗啟動操作程序，以及開啟 Web Console。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .installer import app_dir
from .shell import OperationError

# 有「應用程式模式」的瀏覽器：獨立視窗、沒有網址列
APP_BROWSERS = (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser", "microsoft-edge",
    "microsoft-edge-stable", "vivaldi",
)  # fmt: skip


def start_worker(
    deployment: Path, operation: str, target: str | None = None, interrupt_work: bool = False
) -> subprocess.Popen:
    """操作在自己的 session 執行，視窗關閉後繼續。"""
    command = [sys.executable, "-m", "telenexus_desktop.worker", operation, str(deployment)]
    if target:
        command += ["--target", target]
    if interrupt_work:
        command.append("--interrupt-work")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent.parent), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.Popen(
        command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, cwd="/",  # python -m 會先找目前目錄的模組
    )  # fmt: skip


def restart_app(path: Path | None, upgrade: bool) -> None:
    """以剛安裝的版本取代目前的程序；upgrade 時新視窗會接著顯示升級確認。"""
    program = str(app_dir() / "telenexus-desktop")
    os.execv(sys.executable, [sys.executable, program, *([str(path)] if path else []), *(["--upgrade"] if upgrade else [])])


def check_console(url: str) -> None:
    """確認頁面真的打得開，避免開出一個空白視窗。"""
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            if response.status == 200:
                return
            reason = f"回應 {response.status}"
    except urllib.error.HTTPError as error:
        reason = f"回應 {error.code}"
    except OSError as error:
        reason = str(getattr(error, "reason", error))
    raise OperationError("Web Console 還沒準備好。請確認主服務已啟動，稍等一下再試。", f"{url}：{reason}")


def open_console(url: str) -> str:
    """開啟 Web Console，回傳使用的方式。"""
    browser = next((path for name in APP_BROWSERS if (path := shutil.which(name))), None)
    command = [browser, f"--app={url}"] if browser else ["xdg-open", url]
    try:
        subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
    except OSError as error:
        raise OperationError("找不到可以使用的瀏覽器。", f"請自行開啟 {url}") from error
    return "app" if browser else "default"
