"""執行外部命令，以及不讓 token 進入紀錄的遮蔽。"""

from __future__ import annotations

import os
import re
import signal
import subprocess
from contextlib import suppress
from pathlib import Path

# 只帶必要的環境變數：桌面環境裡的 COMPOSE_*、WEB_PORT 之類會蓋過部署的 .env，操作到別的專案或連接埠。
_KEPT_ENV = {
    "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TZ", "TMPDIR", "XDG_RUNTIME_DIR",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
    "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "DOCKER_CERT_PATH", "DOCKER_TLS_VERIFY",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
}  # fmt: skip


class OperationError(Exception):
    """可以直接給使用者看的失敗。`detail` 是命令輸出等補充。"""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail.strip()


class Interrupted(BaseException):
    """系統要求停止（登出、關機）。

    不繼承 Exception：途中有些命令失敗是可以繼續的，那些 except 不能把停止的要求當成命令失敗。
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
        self.detail = ""


def ignore_termination() -> None:
    """之後的收尾要做完，不再接受停止的要求。"""
    with suppress(ValueError):  # 不在主執行緒時不能設定
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


def clean_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in _KEPT_ENV}
    env["PATH"] = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    return env


def run(args: list[str], *, cwd: Path | None = None, timeout: float = 60) -> str:
    """執行命令並回傳 stdout；失敗時拋出 OperationError，detail 是完整的輸出。"""
    try:
        done = subprocess.run(
            args, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
            text=True, errors="replace", check=False,
        )  # fmt: skip
    except FileNotFoundError as error:
        raise OperationError(f"找不到命令 {args[0]}。") from error
    except OSError as error:
        raise OperationError(f"無法執行命令 {args[0]}。", str(error)) from error
    except subprocess.TimeoutExpired as error:
        raise OperationError(f"命令超過 {timeout:.0f} 秒沒有完成：{' '.join(args[:3])}") from error
    if done.returncode != 0:
        output = done.stderr.strip() or done.stdout.strip()
        raise OperationError(f"命令失敗（結束碼 {done.returncode}）：{' '.join(args[:3])}", output)
    return done.stdout


DETAIL_LIMIT = 4000
_SECRET_KEY = re.compile(r"TOKEN|SECRET|PASS|KEY|CREDENTIAL|AUTH", re.IGNORECASE)
_TELEGRAM_TOKEN = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{30,}")


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return values
    for line in lines:
        match = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if not match:
            continue
        # 和 Compose 相同：引號外、前面有空白的 # 之後是註解
        quoted = re.match(r"""(['"])(.*?)\1\s*(?:#.*)?$""", match[2])
        values[match[1]] = quoted[2] if quoted else re.sub(r"(^|\s+)#.*$", "", match[2])
    return values


class Redactor:
    """把 .env 裡的密碼、token 與任何像 Telegram token 的字串換成 ***。"""

    def __init__(self, env_file: Path) -> None:
        secrets = {v for k, v in parse_env_file(env_file).items() if _SECRET_KEY.search(k) and len(v) >= 4}
        # 先換長的，避免一個值是另一個的開頭時留下後半段
        self._secrets = sorted(secrets, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "***")
        return _TELEGRAM_TOKEN.sub("***", text)

    def tail(self, text: str) -> str:
        """給使用者看的最後一段。只在這裡截斷：先截斷再遮蔽，會留下切成兩半而認不出來的密碼。"""
        return self(text)[-DETAIL_LIMIT:]
