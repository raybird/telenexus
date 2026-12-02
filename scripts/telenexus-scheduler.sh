#!/bin/sh
# telenexus-scheduler <指令> [參數…]
#
# 2026-12-02（issue 0032）：bot 的 cwd 是 /app/workspace，那裡沒有 dist/，技能文件以前寫的相對路徑在容器內無效。
# 切到 APP_PROJECT_DIR 再執行，資料庫位置與直接在 /app 執行相同（compose 另有 DB_PATH）。
set -eu
cd "${APP_PROJECT_DIR:-/app}"
exec node dist/tools/scheduler-cli.js "$@"
