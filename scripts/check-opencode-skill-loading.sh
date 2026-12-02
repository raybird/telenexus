#!/usr/bin/env bash
# 檢查指定映像裡的 opencode 如何載入技能（issue 0032）。
# 內建技能以 symlink 接到專案層 .opencode/skills，這個做法依賴三件事：
#   1. 專案層的 symlink 指向唯讀目錄時照常載入
#   2. symlink 指向不存在的位置時被略過，opencode 不報錯
#   3. 同名技能同時在專案層與全域層時，專案層生效
# 升級 opencode 釘版前後都要跑一次。不需網路，不碰任何部署。
#
# 用法：bash scripts/check-opencode-skill-loading.sh <映像>
#   例：bash scripts/check-opencode-skill-loading.sh ghcr.io/raybird/telenexus:v2.41.0
set -euo pipefail

IMAGE="${1:-}"
if [[ -z "$IMAGE" ]]; then
  echo "用法：bash scripts/check-opencode-skill-loading.sh <映像>" >&2
  exit 2
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/opencode-skill-loading.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

write_skill() {
  # $1 目錄、$2 名稱、$3 描述
  mkdir -p "$1"
  printf -- '---\nname: %s\ndescription: %s\n---\n\n檢查用技能。\n' "$2" "$3" > "$1/SKILL.md"
}

mkdir -p "$WORK/ws/.opencode/skills" "$WORK/home/.config/opencode/skills" "$WORK/builtin"
# 1. 專案層 symlink → 唯讀掛載的目錄
write_skill "$WORK/builtin/linked-skill" linked-skill from-builtin
ln -s /builtin/linked-skill "$WORK/ws/.opencode/skills/linked-skill"
# 2. 指向不存在位置的 symlink
ln -s /builtin/missing-skill "$WORK/ws/.opencode/skills/missing-skill"
# 3. 同名：專案層（經由 symlink）與全域層
write_skill "$WORK/builtin/shadowed-skill" shadowed-skill from-project
ln -s /builtin/shadowed-skill "$WORK/ws/.opencode/skills/shadowed-skill"
write_skill "$WORK/home/.config/opencode/skills/shadowed-skill" shadowed-skill from-global
chmod -R a+rwX "$WORK"

# 容器內只輸出「名稱<TAB>描述<TAB>位置」，不經 pipe 傳大量 JSON（opencode 的輸出經 pipe 可能被截斷，見 L-11）。
LISTING="$(docker run --rm --network none --entrypoint sh -u "$(id -u):$(id -g)" \
  -e HOME=/h -v "$WORK/home:/h" -v "$WORK/ws:/w" -v "$WORK/builtin:/builtin:ro" -w /w \
  "$IMAGE" -c '
    opencode debug skill > /tmp/skills.json 2> /tmp/skills.err
    code=$?
    if [ "$code" -ne 0 ]; then
      echo "EXIT $code"
      tail -5 /tmp/skills.err
      exit 0
    fi
    node -e "
      const list = JSON.parse(require(\"fs\").readFileSync(\"/tmp/skills.json\", \"utf8\"));
      for (const s of list) console.log([s.name, s.description, s.location].join(\"\\t\"));
    "
  ')"

fail=0
check() {
  # $1 說明、$2 是否通過（0／1）
  if [[ "$2" == 1 ]]; then
    echo "✓ $1"
  else
    echo "✗ $1"
    fail=1
  fi
}
line_of() { printf '%s\n' "$LISTING" | awk -F'\t' -v n="$1" '$1 == n'; }

if printf '%s\n' "$LISTING" | grep -q '^EXIT '; then
  echo "✗ opencode debug skill 失敗："
  printf '%s\n' "$LISTING"
  exit 1
fi

linked="$(line_of linked-skill)"
check "專案層 symlink 指向唯讀目錄時載入（linked-skill）" \
  "$([[ "$linked" == *$'\t'/w/.opencode/skills/linked-skill/SKILL.md ]] && echo 1 || echo 0)"
check "指向不存在位置的 symlink 被略過，opencode exit 0（missing-skill）" \
  "$([[ -z "$(line_of missing-skill)" ]] && echo 1 || echo 0)"
shadowed="$(line_of shadowed-skill)"
check "同名時專案層優先於全域層（shadowed-skill）" \
  "$([[ "$shadowed" == shadowed-skill$'\t'from-project$'\t'* ]] && echo 1 || echo 0)"

if [[ "$fail" -ne 0 ]]; then
  echo
  echo "opencode 載入的技能："
  printf '%s\n' "$LISTING" | cut -f1,3
  exit 1
fi
echo "opencode 的技能載入行為符合內建技能 symlink 的前提（$IMAGE）"
