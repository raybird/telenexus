"""在獨立程序執行一個操作。視窗關閉或當掉都不影響它。

用法：python3 -m telenexus_desktop.worker {start|stop|restart|upgrade|update-app} 部署目錄 [--target vX.Y.Z] [--interrupt-work]
"""

from __future__ import annotations

import argparse
import signal
import sys
import tempfile
import traceback
from contextlib import suppress
from pathlib import Path

from . import installer, releases
from .deployment import Deployment
from .progress import Progress, operation_lock
from .releases import version_key
from .shell import Interrupted, OperationError, Redactor, ignore_termination
from .upgrade import STEPS, Upgrade

READY_TIMEOUT = 240.0


def _simple(deployment: Deployment, operation: str, progress: Progress) -> str:
    progress.step("check")
    deployment.check()
    if operation in ("stop", "restart"):
        progress.step("stop")
        deployment.stop()
    if operation == "stop":
        return "服務已停止，資料都保留著。"
    progress.step("start")
    services = deployment.start()
    progress.step("health")
    problems = deployment.wait_ready(services, READY_TIMEOUT)
    if problems:
        raise OperationError(f"服務沒有全部正常：{'；'.join(problems)}。", deployment.recent_logs(services))
    return "服務已啟動，全部正常。"


SIMPLE_STEPS = {
    "check": "檢查部署",
    "stop": "停止服務",
    "start": "啟動服務",
    "health": "確認服務健康",
}
APP_STEPS = [("download", "下載新版本並核對內容"), ("install", "檢查並換成新版本")]
OPERATION_STEPS = {
    "start": ("check", "start", "health"),
    "stop": ("check", "stop"),
    "restart": ("check", "stop", "start", "health"),
}


def execute(path: Path, operation: str, target: str | None = None, interrupt_work: bool = False) -> bool:
    with operation_lock(path):
        upgrading = operation == "upgrade"
        if upgrading:
            progress = Progress(path, operation, STEPS)
        elif operation == "update-app":
            progress = Progress(path, operation, APP_STEPS, from_version=installer.running_version() or "舊版", to_version=target or "")
        else:
            progress = Progress(path, operation, [(key, SIMPLE_STEPS[key]) for key in OPERATION_STEPS[operation]])
        redact = Redactor(path / ".env")
        try:
            deployment = Deployment(path)
            if upgrading:
                Upgrade(deployment, target or "", interrupt_work=interrupt_work, progress=progress).execute()
                ignore_termination()
                progress.finish(True, f"已升級到 {target}。")
                with suppress(Exception):  # 升級已經成功，後面的事失敗了也不改變結果
                    progress.update(message=f"已升級到 {target}。" + _refresh_app(target or ""))
            elif operation == "update-app":
                _update_app(target or "", progress)
                ignore_termination()
                progress.finish(True, f"桌面程式已更新到 {target}。")
            else:
                progress.finish(True, _simple(deployment, operation, progress))
            return True
        except (OperationError, Interrupted) as error:
            progress.finish(False, redact(error.message), redact.tail(error.detail))
        except BaseException:  # 任何意外都要留下結果，不能讓視窗一直停在進行中
            progress.finish(False, "發生沒有預期的錯誤。", redact.tail(traceback.format_exc()))
        return False


def _download_app(target: str, temp: str) -> Path:
    source = releases.download_bundle(target, Path(temp)) / "desktop"
    if installer.version(source) != target:
        raise OperationError(f"{target} 的部署檔裡沒有相同版本的桌面程式，沒有更新。")
    return source


def _update_app(target: str, progress: Progress) -> None:
    """只更新桌面程式，不碰服務與部署目錄。"""
    with tempfile.TemporaryDirectory(prefix="telenexus-desktop-", ignore_cleanup_errors=True) as temp:
        progress.step("download")
        source = _download_app(target, temp)
        progress.step("install")
        installer.install(source, None)


def _refresh_app(target: str) -> str:
    """升級前沒有先更新桌面程式時，升級後再試一次；失敗不影響升級結果。

    不用部署目錄裡的 desktop/：那是 scripts/install.sh 另外下載的，沒有核對 SHA-256。
    """
    if not installer.is_installed_copy() or version_key(target) <= version_key(installer.version(installer.app_dir())):
        return ""
    with tempfile.TemporaryDirectory(prefix="telenexus-desktop-", ignore_cleanup_errors=True) as temp:
        installer.install(_download_app(target, temp), None)
    return "重新開啟這個視窗後會使用新版的控制程式。"


def _terminated(signum, _frame):
    ignore_termination()  # 只中斷一次，之後要把服務恢復
    raise Interrupted(f"操作被系統要求停止（訊號 {signum}）。")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["start", "stop", "restart", "upgrade", "update-app"])
    parser.add_argument("deployment", type=Path)
    parser.add_argument("--target")
    parser.add_argument("--interrupt-work", action="store_true")
    args = parser.parse_args()
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, _terminated)
    try:
        return 0 if execute(args.deployment, args.operation, args.target, args.interrupt_work) else 1
    except OperationError as error:  # 拿不到鎖：不能動別人的進度檔
        print(error.message, file=sys.stderr)
        return 3
    except Interrupted as error:  # 還沒開始，或結果已經寫好
        print(error.message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
