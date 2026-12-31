"""執行外部命令，以及不讓 token 進入紀錄的遮蔽。"""

from __future__ import annotations

import os
import re
import signal
import subprocess
from collections.abc import Callable, Iterable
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


def run(args: list[str], *, cwd: Path | None = None, timeout: float = 60, merge_stderr: bool = False) -> str:
    """執行命令並回傳 stdout（merge_stderr 時依序包含 stderr）；失敗時拋出 OperationError，detail 是完整的輸出。"""
    try:
        done = subprocess.run(
            args, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge_stderr else subprocess.PIPE, text=True, errors="replace", check=False,
        )  # fmt: skip
    except FileNotFoundError as error:
        raise OperationError(f"找不到命令 {args[0]}。") from error
    except OSError as error:
        raise OperationError(f"無法執行命令 {args[0]}。", str(error)) from error
    except subprocess.TimeoutExpired as error:
        raise OperationError(f"命令超過 {timeout:.0f} 秒沒有完成：{' '.join(args[:3])}") from error
    if done.returncode != 0:
        output = (done.stderr or "").strip() or done.stdout.strip()
        raise OperationError(f"命令失敗（結束碼 {done.returncode}）：{' '.join(args[:3])}", output)
    return done.stdout


DETAIL_LIMIT = 4000
_SECRET_KEY = re.compile(r"TOKEN|SECRET|PASS|KEY|CREDENTIAL|AUTH", re.IGNORECASE)
_NOT_SECRET = {"true", "false", "none", "null"}  # 例如 AUTH_ENABLED=true；換掉會讓整份文字看不懂
# 不在設定裡、但看得出來是密碼的內容，例如模型供應商的金鑰。取代時保留前面的說明，才知道遮掉的是什麼。
# 每個樣式都只看同一行；開頭限制長度，避免很長的行要比對很久而讓視窗停住
_ESCAPED = r"(?<=\\[nrt])"  # 紀錄裡的 JSON 把換行寫成 \n，這個 n 不算前面緊接的文字
_NAME = rf"(?:token|secret|passw(?:or)?d|(?:(?<![a-z])|{_ESCAPED})pass|credentials?|(?:api|access|private)key|[_?&-]key|(?-i:[a-z]Key))(?-i:_[A-Z0-9_]{{1,20}})?"
_IS = r"""\\*["']?[ \t]*(?:=>|[=:])[ \t]*"""
_PATTERNS = (
    re.compile(r"()(?<!\d)\d{6,}:[A-Za-z0-9_-]{30,}"),  # Telegram token；網址裡前面會接著 bot
    re.compile(rf"()(?:(?<![A-Za-z0-9])|{_ESCAPED})(?:sk|pk|rk|gsk|nvapi|hf|gh[oprsu]|github_pat|glpat|xox[a-z])[-_][A-Za-z0-9_-]{{16,}}"),
    re.compile(rf"()(?:(?<![A-Za-z0-9])|{_ESCAPED})(?:AIza[A-Za-z0-9_-]{{16,}}|A[KS]IA[A-Z0-9]{{16}}|xai-[A-Za-z0-9]{{20,}})"),  # xai- 之後不含連字號，否則是模型名稱
    re.compile(rf"()(?:\b|{_ESCAPED})eyJ[A-Za-z0-9_-]{{8,1000}}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*"),  # JWT
    re.compile(rf"""(authorization{_IS}\\*["']?(?:[a-z]+[ \t]+)?)[^\s"'\\,]{{6,}}""", re.IGNORECASE),
    re.compile(rf"((?:\b|{_ESCAPED})bearer[ \t]+)[a-z0-9._~+/=-]{{8,}}", re.IGNORECASE),
    re.compile(r"(--[a-z-]{0,40}(?:token|secret|password|key)[ \t]+)[^\s-]\S{3,}", re.IGNORECASE),  # 命令列參數
    re.compile(rf"((?:\b|{_ESCAPED})basic[ \t]+)(?=[a-z._~+/-]*[\d=])[a-z0-9._~+/=-]{{8,}}", re.IGNORECASE),
    re.compile(r"(\b[a-z][a-z0-9+.-]{0,20}://[^\s/:@]*:)[^\s/@]+(?=@)", re.IGNORECASE),  # 網址裡的帳號密碼
    re.compile(rf"""({_NAME}{_IS}\\*(["']))(?:(?!\2)[^\n\\]|\\(?!["'])){{4,}}""", re.IGNORECASE),  # 有引號：到引號為止
    re.compile(rf"""({_NAME}{_IS})(?!(?:undefined|null|true|false|none)(?![\w-]))[^\s"'&\\]{{5,}}[^\s"'&\\,;]""", re.IGNORECASE),
)  # fmt: skip
_BREAKS = r"\n\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029"  # splitlines() 會分行的字元；顏色碼不跨行
_ANSI = re.compile(rf"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b{_BREAKS}]*(?:\x07|\x1b\\)|\x1b[^{_BREAKS}]")
_HIDDEN = "\ufdd0"  # 暫時代表一個遮掉的字；Unicode 保留給程式內部使用，文字裡就算有，也當成控制字元拿掉
_CONTROL = re.compile(rf"[\x00-\x08\x0b-\x1f\x7f-\x9f{_HIDDEN}]")
_UNSEEN = re.compile(rf"{_ANSI.pattern}|{_CONTROL.pattern}|[{_BREAKS}]")
# 縫隙：前後不是同一個詞。看不見的字元，以及中文等文字和英文、數字的交界
_GAP = re.compile(rf"(?:{_UNSEEN.pattern})+|(?<=[^\x00-\x7f])(?=[A-Za-z0-9])")
# 寫成文字的顏色碼與控制字元，例如 JSON 的 \u001b[32m 與 \f。不含 \a：JSON 沒有這種寫法，加進來會遮掉 C:\ask-… 這類路徑
_WRITTEN_COLOR = re.compile(r"\\(?:u001b|x1b|u\{1b\}|e|033)\[[0-?]*[ -/]*[@-~]", re.IGNORECASE)
_WRITTEN = re.compile(r"\\(?:[bfnrtv]|x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|u\{[0-9A-Fa-f]{1,6}\}|0[0-7]{0,2})")


def _visible_parts(text: str) -> list[str]:
    """拿掉顏色碼與控制字元。換頁、U+2028 這些 splitlines() 會分行的字元，在那裡分成幾段。"""
    return [_CONTROL.sub("", _ANSI.sub("", part)) for part in text.splitlines()]


def _apart(text: str) -> str:
    """在每個縫隙用換行分開。寫成文字的顏色碼與控制字元會顯示出來，所以換成一樣長的空白或歸位字元，位置才對得上。"""
    text = "\n".join(filter(None, _GAP.split(text)))
    text = _WRITTEN_COLOR.sub(lambda found: " " * len(found[0]), text)  # 顏色碼可以夾在名稱與內容之間，和空白一樣
    return _WRITTEN.sub(lambda found: "\r" * len(found[0]), text)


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


def secret_values(environment: dict) -> set[str]:
    """名稱看起來是密碼的那些值。太短的不算，否則一般文字也會被換掉。"""
    found = {str(value) for key, value in environment.items() if value is not None and _SECRET_KEY.search(key)}
    # 紀錄是逐行顯示的，而且會拿掉控制字元
    found |= {line.strip() for value in found for line in value.splitlines()} | {"".join(_visible_parts(value)) for value in found}
    return {value for value in found if len(value) >= 4 and value.lower() not in _NOT_SECRET}


class Redactor:
    """把 .env 裡的密碼、`more` 指定的值，以及任何看起來像金鑰的字串換成 ***。"""

    def __init__(self, env_file: Path, more: Iterable[str] = ()) -> None:
        secrets = {*secret_values(parse_env_file(env_file)), *more}
        # 先換長的，避免一個值是另一個的開頭時留下後半段
        self._secrets = sorted(secrets, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        return "\n".join(self.line(line, original=True) for line in text.split("\n"))

    def line(self, text: str, original: bool = False) -> str:
        """一行文字：拿掉顏色碼與控制字元，再遮蔽。

        同一行用三種方式各看一次，任一種認出來的都要遮蔽：接起來，才認得出被拆開的密碼；在換頁等字元、
        以及在每個縫隙分開，才認得出緊接在其他文字後面的金鑰。不能改成放寬樣式：樣式依序套用，
        前面的多遮了一段，後面的可能就認不出真正的密碼。

        original 再多看一次還留著顏色碼的原文：操作的輸出一直是這樣看的，少了它會漏掉原本遮得到的內容。
        執行紀錄不用：顏色碼會被算成內容，`token: undefined` 有顏色時也會遮掉。
        """
        parts = _visible_parts(text)
        shown = "".join(parts)
        views = dict.fromkeys((shown, "\n".join(filter(None, parts)), _apart(text)))  # 相同的只看一次
        original = original and text != shown
        if len(views) == 1 and not original:
            return self._replace(shown, lambda _secret: "***")

        def hide(secret: str) -> str:
            return re.sub(r"[^\n]", _HIDDEN, secret)  # 長度不變，各種結果才能逐字對照

        seen = [self._replace(view, hide).replace("\n", "") for view in views]  # 樣式都不跨行，換行就等於分開看
        if original:
            masked = self._replace(text, hide)
            ends = [0, *(end for found in _UNSEEN.finditer(text) for end in found.span()), len(text)]
            seen.append("".join(masked[start:end] for start, end in zip(ends[::2], ends[1::2], strict=True)))  # 照原文的位置拿掉看不見的字元
        text = "".join(_HIDDEN if _HIDDEN in same else same[0] for same in zip(*seen, strict=True))
        return re.sub(f"{_HIDDEN}+", "***", text)

    def _replace(self, text: str, hide: Callable[[str], str]) -> str:
        for secret in self._secrets:
            text = text.replace(secret, hide(secret))
        for pattern in _PATTERNS:
            text = pattern.sub(lambda found: found[1] + hide(found[0][len(found[1]) :]), text)
        return text

    def tail(self, text: str) -> str:
        """給使用者看的最後一段。只在這裡截斷：先截斷再遮蔽，會留下切成兩半而認不出來的密碼。"""
        return self(text)[-DETAIL_LIMIT:]
