# iztro vendored bundle — 升級 SOP

本目錄存放 [iztro](https://github.com/SylarLong/iztro) 的預編譯 UMD 單檔，
作為 `extended.*` 補充功能（小限/流月/流日/流時/長生十二神/博士十二神）的計算來源。

- **目前版本**：2.6.1
- **變更紀錄**：iztro 自 2.6.x 起 npm 套件不再附 `CHANGELOG.md`，請查閱 [GitHub Releases](https://github.com/SylarLong/iztro/releases)
- **授權**：MIT（見 `LICENSE`）
- **取得方式**：npm registry tarball，非 `npm install`（本專案維持零工具鏈）

## 為什麼只用 `dist/iztro.min.js`

- iztro 的 `lib/`（CJS）有 4 個 runtime 相依：`dayjs`、`i18next`、`lunar-lite`、`lunar-typescript`。
- `dist/iztro.min.js` 是 webpack UMD bundle，**已將上述 4 個相依全部 inline**，單檔即可運作。
- 因此只需 vendor 這一個檔案，不需要 `node_modules`。

## 載入注意事項（self shim）

UMD bundle 以 `self` 作為全域物件（webpack web target 預設），Node.js 沒有 `self`，
直接 `require` 會拋 `ReferenceError: self is not defined`。

載入前必須注入 shim：

```js
if (typeof self === 'undefined') { global.self = global; }
const iztro = require('./vendor/iztro/iztro.min.js');
```

`iztro-extensions.js` 已內建此 shim。

## 升級步驟

```bash
# 1. 設定目標版本
VER=2.x.x
DEST=bmad-astrology-expert/scripts/vendor/iztro

# 2. 下載並解開 tarball（當作 zip，不執行 npm install）
cd /tmp && rm -rf iztro-up && mkdir iztro-up && cd iztro-up
curl -sL "https://registry.npmjs.org/iztro/-/iztro-${VER}.tgz" -o i.tgz
tar -xzf i.tgz

# 3. 覆蓋 vendored 檔案（不含 .map source map）
cp package/dist/iztro.min.js  "$OLDPWD/$DEST/"
cp package/LICENSE            "$OLDPWD/$DEST/"
cp package/package.json       "$OLDPWD/$DEST/package.json"

# 4. 確認新版仍 self-contained（不靠 node_modules）
cd "$OLDPWD"
node -e "global.self=global; const z=require('./$DEST/iztro.min.js'); console.log('OK', Object.keys(z));"
```

## 升級後驗收

1. **相依檢查**：確認新版 `package.json` 的 `dependencies` 沒有暴增到 UMD 無法 inline 的程度
   （正常情況下 webpack bundle 已全部打包，此步驟僅為警示）。
2. **一致性回歸**：用黃金測試生日跑 `generate_chart.js --extended`，
   確認 `extended._consistencyCheck` 的命宮/身宮/五行局仍與主盤一致。
   ```bash
   node bmad-astrology-expert/scripts/generate_chart.js \
     --year 1980 --month 12 --day 28 --hour 午 --gender male --extended \
     | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['extended']['_consistencyCheck'])"
   ```
3. **Determinism**：同輸入連續跑兩次，比對輸出一致。
4. 若一致性破裂（命宮地支不符），**先不要升版**，記錄差異並評估 iztro 是否變更了演算法或預設流派。
5. **完整驗證**：執行 `bash tests/run-all.sh`；快照差異須逐筆核對並寫入 CHANGELOG（例如 2.6.1 只改變酉宮太陽、太陰、七殺的廟旺陷與 `extended.engine` 版本字串）。
6. **全範圍比對**：1900-2049 逐日比對兩引擎的星曜位置（`_consistencyCheck.starPositions`）、晚子時與 `--target-year` 流年干支，確認沒有新的不一致。
7. **晚子時**：`iztro-extensions.js` 以「隔日早子時」呼叫 iztro，繞過 iztro 本命盤晚子換日不推進月份的問題；升級後確認新版是否已修正，再決定是否保留。

## 與主排盤的關係（重要）

- **主排盤唯一真理來源仍是 `cubshuang-engine.js`**，iztro 僅提供 `extended.*` 補充資料。
- `extended.*` 的所有運限資料建立在 iztro 自身計算的命盤上；
  本專案已驗證（1980-12-28 午時）兩引擎核心盤 100% 一致（命宮/身宮/五行局/天干/14主星）。
- 若未來 iztro 升級導致核心盤分歧，`extended._consistencyCheck` 會標記為 `false`，
  屆時應停止採用該版本或在文件中明示差異。
