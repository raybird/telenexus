#!/usr/bin/env bash
# 安裝 TeleNexus 桌面控制程式：複製到目前使用者的家目錄並加上應用程式圖示，不需要 sudo。
#
#   bash desktop/install.sh [部署目錄]   安裝或更新；省略時使用這個腳本所在的部署
#   bash desktop/install.sh --find       同上，由程式尋找這台電腦上的部署
#   bash desktop/install.sh --remove     移除（部署、資料與備份都不會動）
set -euo pipefail

APP_ID="io.github.raybird.TeleNexus"
PYTHON="/usr/bin/python3" # 和 installer.py 相同
SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/telenexus-desktop"
LAUNCHER="$DATA/applications/$APP_ID.desktop"
ICON="$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"

abort() {
  echo "✗ $*" >&2
  exit 1
}

refresh_desktop() {
  # 只是讓選單早點看到變更；沒有這些工具時，桌面環境自己也會發現
  update-desktop-database -q "$DATA/applications" 2>/dev/null || true
  gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true
}

case "${1:-}" in
  -h | --help)
    sed -n '2,6s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
    exit 0
    ;;
  --remove)
    STATE="${XDG_STATE_HOME:-$HOME/.local/state}/telenexus-desktop"
    for lock in "$STATE"/install.lock "$STATE"/*/lock; do
      [ ! -e "$lock" ] || flock -w 2 "$lock" true || abort "有操作正在進行，請等它完成再移除。"
    done
    rm -rf "$APP" "$DATA"/.telenexus-desktop.* "$STATE" "${XDG_CONFIG_HOME:-$HOME/.config}/telenexus-desktop"
    rm -f "$LAUNCHER" "$ICON"
    refresh_desktop
    echo "✓ 已移除 TeleNexus 桌面控制程式。服務、資料與備份都沒有更動。"
    exit 0
    ;;
  --find) ;;
  -*) abort "不認得的選項：$1" ;;
esac

[ "$(id -u)" -ne 0 ] || abort "請用平常登入桌面的使用者執行，不要加 sudo。"
[ -x "$PYTHON" ] || abort "找不到 $PYTHON，沒有安裝圖示。請先執行：sudo apt install python3"

case "${1:-}" in
  --find) TARGET="--find" ;;
  *) TARGET="$(cd "${1:-$SOURCE/..}" 2>/dev/null && pwd)" || abort "找不到部署目錄：$1" ;;
esac
cd / # python -m 會先找目前目錄的模組；那裡可能有別人放的檔案
PYTHONPATH="$SOURCE" exec "$PYTHON" -B -m telenexus_desktop.installer "$SOURCE" "$TARGET"
