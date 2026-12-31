"""把桌面程式安裝到使用者的家目錄。一行指令、視窗更新、從部署目錄安裝與服務升級都走這裡。

用法：python3 -m telenexus_desktop.installer 來源目錄 {部署目錄|--find}
"""

from __future__ import annotations

import ctypes
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager, suppress
from pathlib import Path

from .config import load_deployment, save_deployment
from .deployment import VERSION_TAG, Deployment, Problem, deployment_directories
from .progress import state_root, write_private
from .releases import version_key
from .shell import OperationError

APP_ID = "io.github.raybird.TeleNexus"
PYTHON = "/usr/bin/python3"  # 系統的 Python 才有 GTK 綁定；pyenv、conda 的通常沒有
GUIDE = "https://github.com/raybird/telenexus/blob/main/docs/installation.md"
PACKAGES = (
    "請先執行：\n  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1\n（需要 Ubuntu 24.10、Debian 13 或更新的版本）"
)
_AT_FDCWD, _RENAME_EXCHANGE = -100, 2


def data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def app_dir() -> Path:
    return data_home() / "telenexus-desktop"


def version(directory: Path) -> str:
    """打包時寫入的版本；從原始碼執行或 v2.46.0 沒有，回傳空字串，視為最舊。"""
    try:
        text = (directory / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return text if VERSION_TAG.match(text) else ""


def running_version() -> str:
    """正在執行的這一份的版本。"""
    return version(Path(__file__).resolve().parent.parent)


def is_installed_copy() -> bool:
    """正在執行的是安裝到家目錄的那一份，而不是部署目錄或原始碼裡的。"""
    return Path(__file__).resolve().parent.parent == app_dir().resolve()


def install(source: Path, deployment: Path | None) -> str:
    """安裝 source 的版本；回傳結果說明。失敗時已安裝的版本不受影響。

    deployment 是要管理的部署；None 代表只更新程式，不改變管理的部署。
    """
    if deployment:
        Deployment(deployment).check_directory()
    try:
        return _install(source, deployment)
    except OSError as error:
        raise OperationError("無法寫入桌面程式的檔案。", str(error)) from error


def _install(source: Path, deployment: Path | None) -> str:
    app = app_dir()
    if version_key(version(app)) <= version_key(version(source)):
        _self_check(source)  # 在建立任何檔案之前
    with _install_lock():
        current, new = version(app), version(source)
        if version_key(current) > version_key(new):
            if deployment:
                save_deployment(deployment)
            return f"已安裝較新的 {current}，沒有換成 {new or '較舊的版本'}。"
        updating = app.exists()
        app.parent.mkdir(parents=True, exist_ok=True)
        _sweep(app)
        stage = Path(tempfile.mkdtemp(prefix=f".{app.name}.", dir=app.parent))
        try:
            _copy(source, stage)
            if updating:
                _add_to_menu(source, app, deployment)
                _swap(stage, app)
            else:  # 選單上看得到圖示時，它指向的程式一定已經在了
                _swap(stage, app)
                try:
                    _add_to_menu(source, app, deployment)
                except BaseException:
                    shutil.rmtree(app, ignore_errors=True)
                    raise
        finally:
            _sweep(app)
        _refresh_desktop()
    reopen = "視窗還開著的話，請關閉再重新開啟。" if updating else "從應用程式選單開啟「TeleNexus」。"
    return f"已安裝{f' {new}' if new else ''}。{reopen}"


@contextmanager
def _install_lock():
    with (state_root() / "install.lock").open("w") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


def _self_check(source: Path) -> None:
    """替換之前先執行一次，確認這台電腦跑得起來。用另外複製的一份，和安裝後的內容與環境相同。"""
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    with tempfile.TemporaryDirectory(prefix="telenexus-desktop-") as temp:
        _copy(source, Path(temp))
        try:
            done = subprocess.run(
                [PYTHON, "-B", str(Path(temp) / "telenexus-desktop"), "--check"], env=env,
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60, check=False,
            )  # fmt: skip
        except (OSError, subprocess.SubprocessError) as error:
            raise OperationError("無法執行桌面程式，沒有安裝。", str(error)) from error
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["沒有說明原因"])[-1]
        raise OperationError("這台電腦無法執行這個版本，通常是缺少 GTK 4 或 libadwaita，沒有安裝。", f"{PACKAGES}\n原因：{reason}")


def _copy(source: Path, stage: Path) -> None:
    """複製整個 desktop/。不挑檔案：執行更新的是舊版，它不知道新版多了什麼。"""

    def copy_file(old: str, new: str) -> None:
        shutil.copy(old, new)
        with open(new, "rb") as file:
            os.fsync(file.fileno())

    shutil.copytree(source, stage, ignore=shutil.ignore_patterns("__pycache__"), copy_function=copy_file, dirs_exist_ok=True)
    stage.chmod(0o755)


def _add_to_menu(source: Path, app: Path, deployment: Path | None) -> None:
    icon = data_home() / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
    _write(icon, (source / "icon.svg").read_text(encoding="utf-8"))
    if deployment:
        save_deployment(deployment)
    _write(data_home() / "applications" / f"{APP_ID}.desktop", _launcher(app))


def _swap(new: Path, app: Path) -> None:
    """換成新版。兩個目錄一次對調，任何時候被中斷，app 都是完整的舊版或新版。"""
    if not app.exists():
        new.rename(app)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(_AT_FDCWD, os.fsencode(new), _AT_FDCWD, os.fsencode(app), _RENAME_EXCHANGE) == 0:
        return
    # 少數檔案系統不支援對調，只能分兩次改名
    old = Path(f"{new}.old")
    app.rename(old)
    try:
        new.rename(app)
    except OSError:
        old.rename(app)
        raise


def _sweep(app: Path) -> None:
    """清掉換下來的舊版，以及以前中斷時留下的暫存。"""
    for path in app.parent.glob(f".{app.name}.*"):
        shutil.rmtree(path, ignore_errors=True)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_private(path, text)
    path.chmod(0o644)


def _launcher(app: Path) -> str:
    # Exec 的引號規則：雙引號內的 \ " ` $ 要跳脫，而字串值本身又把 \ 當跳脫字元，% 要寫成 %%
    program = str(app / "telenexus-desktop").replace("\\", "\\" * 4)
    program = re.sub(r'(["`$])', r"\\\\\1", program).replace("%", "%%")
    return f"""[Desktop Entry]
Type=Application
Name=TeleNexus
Comment=查看、啟停與升級 TeleNexus 服務
Exec={PYTHON} "{program}"
Icon={APP_ID}
Terminal=false
Categories=Utility;
Keywords=AI;Telegram;助理;
StartupNotify=true
StartupWMClass={APP_ID}
"""


def _refresh_desktop() -> None:
    """只是讓選單早點看到變更；沒有這些工具時，桌面環境自己也會發現。"""
    for command in (
        ["update-desktop-database", "-q", str(data_home() / "applications")],
        ["gtk-update-icon-cache", "-q", "-t", str(data_home() / "icons" / "hicolor")],
    ):
        with suppress(OSError, subprocess.SubprocessError):
            subprocess.run(command, capture_output=True, timeout=30, check=False)


# --- 尋找部署 ---------------------------------------------------------------


def locate() -> Path:
    """這台電腦上的部署。不只一個時由使用者選，不自行挑選。"""
    managed = load_deployment()
    managed = managed.resolve() if managed and _is_deployment(managed) else None
    found = set()
    try:
        for path in deployment_directories():
            try:
                Deployment(path).check_directory()
                found.add(path.resolve())
            except Problem as problem:  # 從原始碼建置的，或資料夾已經不在
                if problem.kind == "unreadable":
                    print(f"略過沒有權限讀取的部署：{path}", file=sys.stderr)
    except Problem:
        if not managed:
            raise
        # Docker 沒有開也能更新，繼續管理原本的部署
    if managed:  # 容器被移除時，仍找得到之前管理的部署
        found.add(managed)
    if not found:
        raise Problem(
            "missing", "找不到 TeleNexus 部署，沒有安裝圖示。",
            f"已經有部署的話，在指令最後加上它的資料夾：bash -s -- 部署資料夾\n還沒安裝 TeleNexus 的話，請看 {GUIDE}",
        )  # fmt: skip
    choices = sorted(found)
    return choices[0] if len(choices) == 1 else _choose(choices, managed)


def _is_deployment(path: Path) -> bool:
    try:
        Deployment(path).check_directory()
    except Problem:
        return False
    return True


def _choose(choices: list[Path], managed: Path | None) -> Path:
    listing = "\n".join(f"  {n}. {path}{'（目前管理的）' if path == managed else ''}" for n, path in enumerate(choices, 1))
    try:
        terminal = open("/dev/tty", "r+b", buffering=0)  # noqa: SIM115 - 指令從 stdin 讀入，只能向終端機詢問
    except OSError:
        if managed:
            return managed
        raise Problem(
            "ambiguous", "這台電腦有兩個以上的 TeleNexus 部署，沒有安裝圖示。",
            f"{listing}\n請在指令最後加上要管理的資料夾：bash -s -- 部署資料夾",
        ) from None  # fmt: skip
    with terminal:
        terminal.write(f"這台電腦有兩個以上的 TeleNexus 部署：\n{listing}\n".encode())
        while True:
            terminal.write(f"要管理哪一個？[1-{len(choices)}{'，直接 Enter 維持目前的' if managed else ''}] ".encode())
            line = terminal.readline()
            answer = line.decode(errors="replace").strip()
            if not answer and managed:
                return managed
            if answer.isdecimal() and 1 <= int(answer) <= len(choices):
                return choices[int(answer) - 1]
            if not line:
                raise OperationError("沒有選擇部署，沒有安裝圖示。")


def main() -> int:
    source, target = Path(sys.argv[1]), sys.argv[2]
    try:
        deployment = locate() if target == "--find" else Path(target).resolve()
        message = install(source, deployment)
    except OperationError as error:
        parts = [error.message, getattr(error, "hint", ""), error.detail]
        print("✗ " + "\n".join(part for part in parts if part), file=sys.stderr)
        return 1
    print(f"✓ {message}\n  管理的部署：{deployment}\n  移除：bash '{app_dir()}/install.sh' --remove")
    return 0


if __name__ == "__main__":
    sys.exit(main())
