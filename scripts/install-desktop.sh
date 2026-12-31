#!/usr/bin/env bash
# 一行指令安裝 TeleNexus 桌面控制程式（Linux）。只安裝到目前使用者的家目錄，不需要 sudo。
#
#   curl -fsSL https://github.com/raybird/telenexus/releases/latest/download/install-desktop.sh | bash
#   curl -fsSL …/install-desktop.sh | bash -s -- 部署資料夾
#
# 內容放在函式裡，最後一行才執行：下載不完整時不會執行一半。
set -euo pipefail

REPO="raybird/telenexus"
LATEST="https://api.github.com/repos/$REPO/releases/latest" # 不含草稿與預發布版
PYTHON="/usr/bin/python3"

abort() {
  echo "✗ $*" >&2
  exit 1
}

main() {
  [ "$(uname -s)" = "Linux" ] || abort "桌面控制程式只支援 Linux。"
  [ "$(id -u)" -ne 0 ] || abort "請用平常登入桌面的使用者執行，不要加 sudo。"
  [ -x "$PYTHON" ] || abort "找不到 $PYTHON，沒有安裝。請先執行：sudo apt install python3"
  local command
  for command in curl tar sha256sum; do
    command -v "$command" >/dev/null || abort "找不到 $command，沒有安裝。請先用系統的套件管理程式安裝它。"
  done

  TEMP="$(mktemp -d)"
  trap 'rm -rf "$TEMP"' EXIT

  echo "→ 查詢最新正式版"
  curl -fsSL --retry 2 --max-time 30 -o "$TEMP/release.json" "$LATEST" ||
    abort "無法向 GitHub 查詢最新版本，沒有安裝。請確認網路連線，稍後再試。"

  local found tag url digest
  found="$("$PYTHON" -I - "$TEMP/release.json" <<'PY'
import json
import re
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as file:
        release = json.load(file)
    tag = release["tag_name"]
    asset = next(item for item in release["assets"] if item["name"] == f"telenexus-docker-{tag}.tar.gz")
    url, digest = asset["browser_download_url"], asset.get("digest") or ""
    ok = re.fullmatch(r"v\d+\.\d+\.\d+", tag) and re.fullmatch(r"https://github\.com/\S+", url)
except (OSError, ValueError, KeyError, TypeError, StopIteration):
    ok = False
if not ok:
    sys.exit("✗ GitHub 的回應裡沒有可以使用的正式版，沒有安裝。")
if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
    sys.exit(f"✗ GitHub 沒有提供 {tag} 的 SHA-256，無法確認內容，沒有安裝。")
print(tag, url, digest.removeprefix("sha256:"))
PY
  )" || exit 1
  read -r tag url digest <<<"$found"

  echo "→ 下載 $tag 並核對內容"
  curl -fsSL --retry 2 --max-time 300 -o "$TEMP/bundle.tar.gz" "$url" ||
    abort "下載 $tag 失敗，沒有安裝。請確認網路連線，稍後再試。"
  echo "$digest  $TEMP/bundle.tar.gz" | sha256sum --check --status ||
    abort "下載的 $tag 和 GitHub 提供的 SHA-256 不符，沒有安裝。請再試一次。"
  tar -xzf "$TEMP/bundle.tar.gz" -C "$TEMP" || abort "無法解開 $tag 的檔案，沒有安裝。"

  echo "→ 安裝"
  bash "$TEMP/telenexus-docker/desktop/install.sh" "${1:---find}"
}

main "$@"
