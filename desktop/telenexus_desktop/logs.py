"""服務最近的執行紀錄。只讀取，遮蔽後才交給畫面，不寫到磁碟。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .deployment import SERVICE_NAMES, Deployment
from .shell import OperationError, Redactor, run

TAIL = 500  # 每個服務
LINE_LIMIT = 2000  # 一行可能是整份回應；太長時畫面會卡住
_STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+Z ?")


@dataclass(frozen=True)
class Line:
    stamp: str  # Docker 給的 UTC 時間，長度固定，可以直接比較先後
    service: str  # 顯示用的名稱
    text: str

    def show(self, with_service: bool) -> str:
        try:
            when = f"{datetime.fromisoformat(self.stamp).astimezone():%m-%d %H:%M:%S}"
        except ValueError:
            when = self.stamp
        return f"{when}  [{self.service}] {self.text}" if with_service else f"{when}  {self.text}"


@dataclass(frozen=True)
class Logs:
    lines: list[Line] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)  # 讀不到紀錄的服務


def read_logs(deployment: Deployment, service: str | None = None) -> Logs:
    """service 是 None 時讀全部服務，依時間排在一起。容器停止後仍讀得到，重建之後就只有新的。"""
    deployment.check()
    redact = Redactor(deployment.path / ".env", deployment.secrets())
    lines, unreadable, reason = [], [], None
    for box in deployment.containers():
        if service not in (None, box.service):
            continue
        title = SERVICE_NAMES.get(box.service, box.service)
        try:
            # 程式的錯誤多半寫在 stderr，所以要合在一起讀
            output = run(["docker", "logs", "--timestamps", "--tail", str(TAIL), box.id], timeout=30, merge_stderr=True)
        except OperationError as error:
            unreadable.append(title)
            reason = error
            continue
        stamp = ""
        for line in output.split("\n"):  # 歸位字元在 run() 已經換成換行；splitlines() 還會在換頁等字元分行，把密碼拆開
            if found := _STAMP.match(line):
                stamp, line = found[0].rstrip(), line[found.end():]
            # 沒有時間的是同一筆的後半，例如用歸位字元重寫的進度；沿用前面的時間，整行都要遮蔽
            if found or line:
                text = redact.line(line)  # 遮蔽之後才截斷，避免留下半截密碼
                lines.append(Line(stamp, title, text if len(text) <= LINE_LIMIT else f"{text[:LINE_LIMIT]}…（以下省略）"))
    if reason and not lines:
        # 讀到一半才失敗時，錯誤內容包含已經讀到的紀錄，一樣要遮蔽
        raise OperationError("讀不到執行紀錄。", "\n".join(redact.line(line) for line in (reason.detail or reason.message).split("\n"))) from reason
    return Logs(sorted(lines, key=lambda line: line.stamp), unreadable)
