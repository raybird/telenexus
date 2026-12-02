#!/usr/bin/env bash
set -euo pipefail

# install.sh 安裝/升級路徑的靜態驗證 (全走 --dry-run,不碰網路下載與檔案寫入)

cd "$(dirname "${BASH_SOURCE[0]}")/.."

output="$(bash scripts/install.sh --upgrade --version v2.20.0 --dry-run)"

if [[ "$output" != *"telenexus-docker-v2.20.0.tar.gz"* ]]; then
  echo "FAIL: --upgrade 應使用指定版本的 docker bundle" >&2
  exit 1
fi

if [[ "$output" != *"dry-run: 會下載"* ]]; then
  echo "FAIL: --dry-run 應顯示將下載的 bundle URL" >&2
  exit 1
fi

if [[ "$output" != *"保留既有 .env"* ]]; then
  echo "FAIL: 升級流程必須聲明保留 .env" >&2
  exit 1
fi

if ! grep -q "docker compose pull" scripts/install.sh; then
  echo "FAIL: 安裝流程應以 docker compose pull 取得預建映像 (不在本機 build)" >&2
  exit 1
fi

if ! grep -q "docker compose up -d --force-recreate" scripts/install.sh; then
  echo "FAIL: 升級流程應 force-recreate 換上新映像" >&2
  exit 1
fi

if ! grep -q 'cp .env.example .env' scripts/install.sh; then
  echo "FAIL: 首次安裝應由 .env.example 建立 .env" >&2
  exit 1
fi

if ! grep -q 'START_DEFAULT="y"' scripts/install.sh; then
  echo "FAIL: --upgrade 的預設應為 y —— 使用者打了 --upgrade 就是要升級" >&2
  exit 1
fi

if ! grep -q 'START_DEFAULT="n"' scripts/install.sh; then
  echo "FAIL: 全新安裝的預設應為 n —— 此時 .env 尚未填入 token" >&2
  exit 1
fi

if ! grep -q "容器還跑著舊版映像" scripts/install.sh; then
  echo "FAIL: 升級模式必須在問句前說明容器仍是舊版" >&2
  exit 1
fi

if ! grep -q "服務會短暫中斷" scripts/install.sh; then
  echo "FAIL: 預設為 y 就必須事先告知會重建容器、服務中斷" >&2
  exit 1
fi

if ! grep -q "尚未套用，容器仍是舊版" scripts/install.sh; then
  echo "FAIL: 升級時選擇略過，必須明說升級沒生效,不能靜默帶過" >&2
  exit 1
fi

# --- issue 0032 SCN-009：實際跑一次 --upgrade（本機 bundle、假的 curl／docker、沒有 tty） -------------
# skills/ 屬於 release，升級時整個換掉：bundle 已移除的技能不能留在部署的 skills/（它會被建成 link）。
# 使用者狀態（.env、ai-config.yaml、data/、workspace/）不變；舊部署根目錄的 AGENTS.md 不再掛載，留在原處。

if ! grep -q 'bot/AGENTS.md' scripts/install.sh; then
  echo "FAIL: 衝突清單應改成 bot/AGENTS.md（bot 指引檔的新位置）" >&2
  exit 1
fi

repo="$(pwd)"
sandbox="$(mktemp -d "${TMPDIR:-/tmp}/telenexus-installer.XXXXXX")"
trap 'rm -rf "$sandbox"' EXIT

# 依 release.yml 的打包步驟組 bundle（不 pin 映像版本，這裡用不到）。
bundle_root="$sandbox/build/telenexus-docker"
mkdir -p "$bundle_root/scripts" "$bundle_root/bot"
cp docker-compose.release.yml "$bundle_root/docker-compose.yml"
cp .env.example ai-config.example.yaml LICENSE "$bundle_root/"
cp bot/AGENTS.md "$bundle_root/bot/AGENTS.md"
cp -R skills "$bundle_root/skills"
cp scripts/install.sh "$bundle_root/scripts/install.sh"
tar -czf "$sandbox/bundle.tar.gz" -C "$sandbox/build" telenexus-docker

mkdir -p "$sandbox/bin"
cat > "$sandbox/bin/curl" <<CURL
#!/usr/bin/env bash
# 只接受下載 bundle（-o 目的檔）；其他請求一律失敗，確保測試不碰網路。
out=""
while ((\$#)); do
  if [[ "\$1" == "-o" ]]; then out="\$2"; shift 2; else shift; fi
done
[[ -n "\$out" ]] || exit 22
cp "$sandbox/bundle.tar.gz" "\$out"
CURL
cat > "$sandbox/bin/docker" <<DOCKER
#!/usr/bin/env bash
echo "docker \$*" >> "$sandbox/docker-calls.log"
DOCKER
chmod +x "$sandbox/bin/curl" "$sandbox/bin/docker"

# 舊部署：skills/ 留著 bundle 已經沒有的技能，根目錄還有舊的 AGENTS.md。
deploy="$sandbox/deploy"
mkdir -p "$deploy/skills/agent-browser" "$deploy/skills/tao-of-opencode/references" "$deploy/skills/memory" \
  "$deploy/data" "$deploy/workspace/.opencode/skills/my-skill" "$deploy/scripts"
echo "legacy" > "$deploy/skills/agent-browser/SKILL.md"
echo "legacy" > "$deploy/skills/tao-of-opencode/references/x.md"
echo "old memory" > "$deploy/skills/memory/SKILL.md"
echo "image: ghcr.io/raybird/telenexus:v2.41.0" > "$deploy/docker-compose.yml"
echo "OLD BOT GUIDE" > "$deploy/AGENTS.md"
printf 'TELEGRAM_TOKEN=keep-me\nPUID=1000\nPGID=1000\n' > "$deploy/.env"
echo "model: keep-me" > "$deploy/ai-config.yaml"
echo "db" > "$deploy/data/moltbot.db"
echo "user skill" > "$deploy/workspace/.opencode/skills/my-skill/SKILL.md"
cp scripts/install.sh "$deploy/scripts/install.sh"

user_state() {
  (cd "$deploy" && find .env ai-config.yaml data workspace AGENTS.md -type f -print0 | sort -z | xargs -0 sha256sum)
}
before="$(user_state)"
skills_inode="$(stat -c %i "$deploy/skills")"

if ! (cd "$deploy" && PATH="$sandbox/bin:$PATH" setsid -w bash "$repo/scripts/install.sh" --upgrade --version v9.9.9 \
  > "$sandbox/install.log" 2>&1 < /dev/null); then
  echo "FAIL: 本機 bundle 的 --upgrade 失敗：" >&2
  cat "$sandbox/install.log" >&2
  exit 1
fi

if ! diff -r "$bundle_root/skills" "$deploy/skills" > "$sandbox/skills.diff"; then
  echo "FAIL: 升級後 skills/ 要與 bundle 完全相同（bundle 已移除的技能不能留下）：" >&2
  cat "$sandbox/skills.diff" >&2
  exit 1
fi

# 執行中的容器以 bind mount 掛著 skills/：目錄本身要保留，只換內容（2026-12-02 審查 S2）。
if [[ "$(stat -c %i "$deploy/skills")" != "$skills_inode" ]]; then
  echo "FAIL: 升級要保留 skills/ 目錄本身（inode 不變），否則執行中的容器會看到空的 /app/skills" >&2
  exit 1
fi

if ! cmp -s bot/AGENTS.md "$deploy/bot/AGENTS.md"; then
  echo "FAIL: 升級後要有 bot/AGENTS.md（compose 掛載來源）" >&2
  exit 1
fi

if [[ "$(user_state)" != "$before" ]]; then
  echo "FAIL: .env、ai-config.yaml、data/、workspace/ 與舊的 AGENTS.md 都不能被改動" >&2
  diff <(echo "$before") <(user_state) >&2 || true
  exit 1
fi

if ! grep -q "docker compose up -d --force-recreate" "$sandbox/docker-calls.log"; then
  echo "FAIL: 沒有 tty 的 --upgrade 應以預設值繼續重建容器" >&2
  exit 1
fi

# 全新安裝（空目錄、沒有 tty）：解出部署檔與 bot 指引檔，由 .env.example 建立 .env，預設不啟動服務。
fresh="$sandbox/fresh"
mkdir -p "$fresh"
: > "$sandbox/docker-calls.log"
if ! (cd "$fresh" && PATH="$sandbox/bin:$PATH" setsid -w bash "$repo/scripts/install.sh" --version v9.9.9 \
  > "$sandbox/install-fresh.log" 2>&1 < /dev/null); then
  echo "FAIL: 本機 bundle 的全新安裝失敗：" >&2
  cat "$sandbox/install-fresh.log" >&2
  exit 1
fi
for path in docker-compose.yml bot/AGENTS.md .env ai-config.yaml; do
  if [[ ! -f "$fresh/$path" ]]; then
    echo "FAIL: 全新安裝後應有 $path" >&2
    exit 1
  fi
done
if ! diff -r "$bundle_root/skills" "$fresh/skills" > /dev/null; then
  echo "FAIL: 全新安裝後 skills/ 要與 bundle 相同" >&2
  exit 1
fi
if grep -q "compose up" "$sandbox/docker-calls.log"; then
  echo "FAIL: 全新安裝沒有 tty 時預設不啟動服務（.env 還沒填 token）" >&2
  exit 1
fi

# 目前目錄不是 TeleNexus 部署（例如別的專案也有 skills/）：中止，不動那個 skills/。
other="$sandbox/other-project"
mkdir -p "$other/skills/mine"
echo "keep" > "$other/skills/mine/SKILL.md"
echo "services: {}" > "$other/docker-compose.yml"
if (cd "$other" && PATH="$sandbox/bin:$PATH" setsid -w bash "$repo/scripts/install.sh" --upgrade --version v9.9.9 \
  > "$sandbox/install-other.log" 2>&1 < /dev/null); then
  echo "FAIL: docker-compose.yml 不是 TeleNexus 部署時 --upgrade 應中止" >&2
  exit 1
fi
if [[ "$(cat "$other/skills/mine/SKILL.md" 2>/dev/null)" != "keep" ]]; then
  echo "FAIL: 不是 TeleNexus 部署時不能動它的 skills/" >&2
  exit 1
fi

# bundle 裡沒有 skills/（打包出錯）：中止，不刪部署原有的 skills/。
rm -rf "$bundle_root/skills"
tar -czf "$sandbox/bundle.tar.gz" -C "$sandbox/build" telenexus-docker
skills_before="$(cd "$deploy" && find skills -type f -print0 | sort -z | xargs -0 sha256sum)"
if (cd "$deploy" && PATH="$sandbox/bin:$PATH" setsid -w bash "$repo/scripts/install.sh" --upgrade --version v9.9.9 \
  > "$sandbox/install-broken.log" 2>&1 < /dev/null); then
  echo "FAIL: bundle 沒有 skills/ 時 --upgrade 應中止" >&2
  exit 1
fi
if [[ "$(cd "$deploy" && find skills -type f -print0 | sort -z | xargs -0 sha256sum)" != "$skills_before" ]]; then
  echo "FAIL: bundle 沒有 skills/ 時不能刪掉部署原有的 skills/" >&2
  exit 1
fi

echo "installer upgrade checks passed"
