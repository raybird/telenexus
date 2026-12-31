#!/usr/bin/env bash
# 安裝 TeleNexus 桌面控制程式：複製到目前使用者的家目錄並加上應用程式圖示，不需要 sudo。
#
#   bash desktop/install.sh [部署目錄]   安裝或更新；省略時使用這個腳本所在的部署
#   bash desktop/install.sh --remove     移除（部署、資料與備份都不會動）
set -euo pipefail

APP_ID="io.github.raybird.TeleNexus"
PYTHON="/usr/bin/python3" # 系統的 Python 才有 GTK 綁定；pyenv、conda 的通常沒有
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
    sed -n '2,5s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
    exit 0
    ;;
  --remove)
    STATE="${XDG_STATE_HOME:-$HOME/.local/state}/telenexus-desktop"
    for lock in "$STATE"/*/lock; do
      [ ! -e "$lock" ] || flock -w 2 "$lock" true || abort "有操作正在進行，請等它完成再移除。"
    done
    rm -rf "$APP" "$STATE" "${XDG_CONFIG_HOME:-$HOME/.config}/telenexus-desktop"
    rm -f "$LAUNCHER" "$ICON"
    refresh_desktop
    echo "✓ 已移除 TeleNexus 桌面控制程式。服務、資料與備份都沒有更動。"
    exit 0
    ;;
  -*) abort "不認得的選項：$1" ;;
esac

[ "$(id -u)" -ne 0 ] || abort "請用平常登入桌面的使用者執行，不要加 sudo。"

DEPLOYMENT="$(cd "${1:-$SOURCE/..}" 2>/dev/null && pwd)" || abort "找不到部署目錄：$1"

"$PYTHON" -B - <<'PY' 2>/dev/null || abort "缺少 GTK 4 或 libadwaita，沒有安裝圖示。請先執行：
  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
（需要 Ubuntu 24.10、Debian 13 或更新的版本）"
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: F401

Adw.Spinner  # libadwaita 1.6 起才有，是用到的元件裡最新的
PY

PYTHONPATH="$SOURCE" "$PYTHON" -B - "$DEPLOYMENT" <<'PY' || exit 1
import sys
from pathlib import Path

from telenexus_desktop.config import save_deployment
from telenexus_desktop.deployment import Deployment, Problem

path = Path(sys.argv[1])
try:
    Deployment(path).check_directory()
except Problem as problem:
    sys.exit(f"✗ {problem.message}\n  {path}\n  {problem.hint}")
save_deployment(path)
PY

mkdir -p "$DATA/applications" "$(dirname "$ICON")"
NEXT="$(mktemp -d "$DATA/.telenexus-desktop.XXXXXX")"
trap 'rm -rf "$NEXT"' EXIT
mkdir "$NEXT/telenexus_desktop"
cp "$SOURCE"/telenexus_desktop/*.py "$NEXT/telenexus_desktop/"
cp "$SOURCE/telenexus-desktop" "$SOURCE/install.sh" "$SOURCE/icon.svg" "$NEXT/"
chmod 755 "$NEXT"
rm -rf "$APP"
mv "$NEXT" "$APP"
cp "$APP/icon.svg" "$ICON"

# Exec 的引號規則：雙引號內的 \ " ` $ 要跳脫，而字串值本身又把 \ 當跳脫字元，% 要寫成 %%
escaped="$(printf '%s' "$APP/telenexus-desktop" | sed -e 's/\\/\\\\\\\\/g' -e 's/["`$]/\\\\&/g' -e 's/%/%%/g')"
cat > "$LAUNCHER" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TeleNexus
Comment=查看、啟停與升級 TeleNexus 服務
Exec=$PYTHON "$escaped"
Icon=$APP_ID
Terminal=false
Categories=Utility;
Keywords=AI;Telegram;助理;
StartupNotify=true
StartupWMClass=$APP_ID
DESKTOP
refresh_desktop

echo "✓ 已安裝。從應用程式選單開啟「TeleNexus」。"
echo "  管理的部署：$DEPLOYMENT"
echo "  移除：bash '$APP/install.sh' --remove"
