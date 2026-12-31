"""查詢 GitHub 上的正式版、更新說明，以及下載部署檔。"""

from __future__ import annotations

import hashlib
import http.client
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
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"  # 不含草稿與預發布版
TAG_URL = f"https://api.github.com/repos/{REPO}/releases/tags/{{tag}}"
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/{{tag}}/CHANGELOG.md"


@dataclass(frozen=True)
class Update:
    current: str
    latest: str
    notes: str

    @property
    def available(self) -> bool:
        return version_key(self.latest) > version_key(self.current)


def version_key(tag: str) -> tuple[int, ...]:
    """可以比較大小的版本；空字串（沒有版本）比任何版本都舊。"""
    return tuple(int(part) for part in tag.lstrip("v").split(".") if part)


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
    except (OSError, http.client.HTTPException) as error:
        raise OperationError("讀取 GitHub 的回應時中斷，請再試一次。", str(error)) from error


def _latest_release() -> dict:
    try:
        release = json.loads(_read(LATEST_URL))
        latest = release["tag_name"]
    except (ValueError, KeyError, TypeError) as error:
        raise OperationError("GitHub 的回應格式不正確。", str(error)) from error
    if not isinstance(latest, str) or not VERSION_TAG.match(latest):
        raise OperationError("最新版本的名稱格式不正確。", str(latest))
    return release


def latest_version() -> str:
    return _latest_release()["tag_name"]


def check_update(current: str) -> Update:
    release = _latest_release()
    latest = release["tag_name"]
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


def _bundle_asset(tag: str) -> tuple[str, str]:
    """指定正式版的部署檔網址與 SHA-256。"""
    name = f"telenexus-docker-{tag}.tar.gz"
    try:
        release = json.loads(_read(TAG_URL.format(tag=tag)))
        asset = next((item for item in release["assets"] if item["name"] == name), None)
        if release["draft"] or release["prerelease"] or not asset:
            raise OperationError(f"{tag} 不是可以使用的正式版。")
        url, digest = asset["browser_download_url"], asset.get("digest") or ""
    except (ValueError, KeyError, TypeError) as error:
        raise OperationError("GitHub 的回應格式不正確。", str(error)) from error
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise OperationError(f"GitHub 沒有提供 {tag} 的 SHA-256，無法確認內容，沒有下載。")
    return url, digest.removeprefix("sha256:")


def download_bundle(tag: str, target: Path) -> Path:
    """下載指定版本的部署檔，內容和 GitHub 提供的 SHA-256 相符才解開；回傳解開後的目錄。"""
    archive = target / "bundle.tar.gz"
    url, expected = _bundle_asset(tag)
    try:
        with _open(url, 60) as response, archive.open("wb") as file:
            shutil.copyfileobj(response, file)
        with archive.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != expected:
            raise OperationError(f"下載的 {tag} 和 GitHub 提供的 SHA-256 不符，沒有使用它。請再試一次。", f"應為 {expected}\n實際 {actual}")
        with tarfile.open(archive) as tar:
            tar.extractall(target, filter="data")
    except (OSError, EOFError, http.client.HTTPException, tarfile.TarError) as error:
        raise OperationError(f"下載 {tag} 的部署檔失敗。", str(error)) from error
    bundle = target / "telenexus-docker"
    if not (bundle / "docker-compose.yml").is_file() or not (bundle / "scripts" / "install.sh").is_file():
        raise OperationError(f"{tag} 的部署檔內容不完整。")
    return bundle
