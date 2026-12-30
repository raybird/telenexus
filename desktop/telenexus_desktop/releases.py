"""查詢 GitHub 上的正式版、更新說明，以及下載部署檔。"""

from __future__ import annotations

import json
import re
import shutil
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .deployment import VERSION_TAG
from .shell import OperationError

REPO = "raybird/telenexus"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/{{tag}}/CHANGELOG.md"
BUNDLE_URL = f"https://github.com/{REPO}/releases/download/{{tag}}/telenexus-docker-{{tag}}.tar.gz"


@dataclass(frozen=True)
class Update:
    current: str
    latest: str
    notes: str

    @property
    def available(self) -> bool:
        return version_key(self.latest) > version_key(self.current)


def version_key(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in tag.lstrip("v").split("."))


def _open(url: str, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": "telenexus-desktop"})
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        reason = "查詢次數已達上限，請稍後再試。" if error.code in (403, 429) else f"伺服器回應 {error.code}。"
        raise OperationError(f"連線 GitHub 失敗：{reason}", url) from error
    except OSError as error:  # URLError、逾時、憑證問題都是 OSError
        raise OperationError("連不到 GitHub，請確認網路連線。", str(error)) from error


def _read(url: str) -> str:
    try:
        with _open(url, 20) as response:
            return response.read().decode("utf-8")
    except OSError as error:
        raise OperationError("讀取 GitHub 的回應時中斷，請再試一次。", str(error)) from error


def check_update(current: str) -> Update:
    try:
        release = json.loads(_read(LATEST_URL))
        latest = release["tag_name"]
    except (ValueError, KeyError, TypeError) as error:
        raise OperationError("GitHub 的回應格式不正確。", str(error)) from error
    if not isinstance(latest, str) or not VERSION_TAG.match(latest):
        raise OperationError("最新版本的名稱格式不正確。", str(latest))
    update = Update(current, latest, (release.get("body") or "").strip())
    if not update.available:
        return update
    try:
        notes = changes_between(_read(CHANGELOG_URL.format(tag=latest)), current, latest)
    except OperationError:
        notes = ""  # 讀不到更新紀錄不妨礙升級，改用發布頁的說明
    return Update(current, latest, notes or update.notes or "這個版本沒有提供更新說明。")


def changes_between(changelog: str, current: str, latest: str) -> str:
    """取出比 current 新、到 latest 為止的每個版本段落。"""
    sections = re.split(r"^(?=## \d+\.\d+\.\d+)", changelog, flags=re.MULTILINE)[1:]
    low, high = version_key(current), version_key(latest)
    picked = [s.strip() for s in sections if low < version_key(re.match(r"## (\d+\.\d+\.\d+)", s)[1]) <= high]
    return "\n\n".join(picked)


def download_bundle(tag: str, target: Path) -> Path:
    """下載並解開指定版本的部署檔，回傳解開後的目錄。"""
    archive = target / "bundle.tar.gz"
    try:
        with _open(BUNDLE_URL.format(tag=tag), 60) as response, archive.open("wb") as file:
            shutil.copyfileobj(response, file)
        with tarfile.open(archive) as tar:
            tar.extractall(target, filter="data")
    except (OSError, EOFError, tarfile.TarError) as error:
        raise OperationError(f"下載 {tag} 的部署檔失敗。", str(error)) from error
    bundle = target / "telenexus-docker"
    if not (bundle / "docker-compose.yml").is_file() or not (bundle / "scripts" / "install.sh").is_file():
        raise OperationError(f"{tag} 的部署檔內容不完整。")
    return bundle
