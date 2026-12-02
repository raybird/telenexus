#!/usr/bin/env node
// =============================================================================
// HTML 命盤排版 CLI (render_chart_html.js)
// 把 generate_chart.js 輸出的 JSON 排成一份完整自足的 HTML 命盤（樣式內嵌、不含 script、不引用外部資源）。
// 只排版，不做任何命理計算。
// 用法: node generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male | node render_chart_html.js --output chart.html
//       node render_chart_html.js --input chart.json --output chart.html
// =============================================================================

const fs = require('fs');
const { STAR_GROUPS, GRID_LAYOUT, readInput, loadChart, parseStar, brightnessKey, brightnessTable } = require('./chart-render-input');

// 四化的標示類別；顏色定義在樣式中，只用來區分
const HUA_CLASSES = { 祿: 'hua-lu', 權: 'hua-quan', 科: 'hua-ke', 忌: 'hua-ji' };

// 版面與配色。格式有意變更時，先改 tests/fixtures/chart-html/handmade/ 的手寫基準，再改這裡
const STYLE = `:root {
  color-scheme: light dark;
  --bg: #ffffff;
  --text: #1f2328;
  --muted: #57606a;
  --line: #8c959f;
  --life-bg: #fff4d6;
  --body-mark: #0969da;
  --hua-lu: #8a5a00;
  --hua-quan: #6f42c1;
  --hua-ke: #116329;
  --hua-ji: #cf222e;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117;
    --text: #e6edf3;
    --muted: #9ea7b3;
    --line: #6e7681;
    --life-bg: #2b2412;
    --body-mark: #58a6ff;
    --hua-lu: #e3b341;
    --hua-quan: #bc8cff;
    --hua-ke: #56d364;
    --hua-ji: #ff7b72;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 1rem;
  background: var(--bg);
  color: var(--text);
  font-family: system-ui, -apple-system, "Segoe UI", "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
  line-height: 1.5;
}
main { max-width: 60rem; margin: 0 auto; }
p, ul { margin: 0; padding: 0; }
ul { list-style: none; }
.chart-scroll { overflow-x: auto; }
.chart {
  width: 100%;
  min-width: 44rem;
  table-layout: fixed;
  border-collapse: collapse;
}
.chart td {
  width: 25%;
  border: 1px solid var(--line);
  padding: 0.5rem;
  vertical-align: top;
  overflow-wrap: anywhere;
}
.chart .palace { position: relative; padding-bottom: 2.25rem; }
.chart .center { vertical-align: middle; }
.chart .life { background: var(--life-bg); }
.chart .body { box-shadow: inset 0 0 0 2px var(--body-mark); }
.stem-branch { color: var(--muted); }
.minor-stars li { display: inline-block; max-width: 100%; }
.brightness { color: var(--muted); }
.hua { margin-left: 0.15em; }
.hua-lu { color: var(--hua-lu); }
.hua-quan { color: var(--hua-quan); }
.hua-ke { color: var(--hua-ke); }
.hua-ji { color: var(--hua-ji); }
.center .hua, .summary .hua { margin-left: 0; }
.major-cycle { position: absolute; left: 0.5rem; right: 0.5rem; bottom: 0.5rem; color: var(--muted); }
.summary { margin-top: 1rem; }
.annual { padding-left: 1em; }
.note { color: var(--muted); }`;

function printUsage() {
    console.error('用法: node generate_chart.js <出生參數> | node render_chart_html.js --output chart.html');
    console.error('      node render_chart_html.js --input chart.json --output chart.html');
    console.error('  輸入為 generate_chart.js 的 JSON；未指定 --input 時讀取標準輸入');
    console.error('  --output <路徑> 把 HTML 寫成檔案（成功才寫，失敗時不建立也不覆寫）；未指定時輸出到標準輸出');
    console.error('  只排版，不做命理計算；輸入不是成功的排盤結果時以非 0 結束，不輸出命盤');
}

function fail(message) {
    console.error(`錯誤: ${message}`);
    process.exit(1);
}

function parseArgs() {
    const args = process.argv.slice(2);
    const params = {};

    for (let i = 0; i < args.length; i++) {
        const token = args[i];
        if (token === '--help') {
            params.help = true;
        } else if (token === '--input') {
            const value = args[i + 1];
            if (value === undefined || value.startsWith('--')) {
                fail('參數 --input 缺少值');
            }
            params.input = value;
            i += 1;
        } else if (token === '--output') {
            const value = args[i + 1];
            if (value === undefined || value.startsWith('--')) {
                fail('參數 --output 缺少值');
            }
            params.output = value;
            i += 1;
        } else {
            fail(`未知參數: ${token}`);
        }
    }

    return params;
}

const HTML_ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', '\'': '&#39;' };

// 來自 JSON 的值一律經過這裡才寫進 HTML，而且只放在元素的文字內容，不放進屬性、<title> 或 <style>
function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (ch) => HTML_ESCAPES[ch]);
}

// 四化的文字照常顯示，另加類別以顏色區分；不是祿權科忌的標記只顯示文字
function hua(text, mark) {
    return HUA_CLASSES[mark] ? `<span class="hua ${HUA_CLASSES[mark]}">${escapeHtml(text)}</span>` : escapeHtml(text);
}

function fourTransformations(values) {
    return [['L', '祿'], ['Q', '權'], ['K', '科'], ['J', '忌']].map(([key, mark]) => hua(values[key] + mark, mark)).join(' ');
}

// 「天同[忌]」→ 主星「<b>天同</b>(陷)化忌」（亮度可用時才有括號），其餘星曜「文昌化忌」
function starItem(raw, main, brightness) {
    const star = parseStar(raw);
    const name = escapeHtml(star.name);
    return '<li>' + (main ? `<b>${name}</b>` : name) +
        (brightness ? `<span class="brightness">(${escapeHtml(brightness)})</span>` : '') +
        (star.mark ? hua(`化${star.mark}`, star.mark) : '') + '</li>';
}

// 主星一行一顆，只有主星標廟旺陷；其餘三組各一個清單，空的組別不輸出
function starLists(palace, index, brightness) {
    return STAR_GROUPS.filter((group) => palace[group].length).flatMap((group) => {
        const main = group === 'StarA';
        return [
            `<ul class="${main ? 'main-stars' : 'minor-stars'}">`,
            ...palace[group].map((raw) => starItem(raw, main, main && brightness && brightness.get(brightnessKey(raw, index)))),
            '</ul>'
        ];
    });
}

function palaceCell(chart, index, brightness) {
    const palace = chart.palaceConfiguration[index];
    const name = escapeHtml(palace.MangB.replace(/[【】]/g, '')) + (palace.MangC ? '<span class="body-mark">〔身〕</span>' : '');
    // 命宮與身宮所在的格子另加類別，由樣式標示
    const classes = ['palace'];
    if (palace.MangB === '【命宮】') classes.push('life');
    if (palace.MangC) classes.push('body');
    return [
        `<td class="${classes.join(' ')}">`,
        `<p class="stem-branch">${escapeHtml(palace.MangA)}</p>`,
        `<p class="palace-name">${name}</p>`,
        ...starLists(palace, index, brightness),
        `<p class="major-cycle">大限 ${escapeHtml(chart.majorCycles.cycles.find((cycle) => cycle.palaceIndex === index).ageRange)}</p>`,
        '</td>'
    ];
}

function centerCell(chart) {
    const info = chart.basicInfo;
    const lines = [
        `公曆：${escapeHtml(info.solarDate)}`,
        `農曆：${escapeHtml(info.lunarDate)}`,
        `性別：${escapeHtml(info.gender)}`
    ];
    if (info.location) {
        lines.push(`出生地：${escapeHtml(info.location)}`);
    }
    lines.push(
        `命宮：${escapeHtml(info.lifePalace)}`,
        `身宮：${escapeHtml(info.bodyPalace)}`,
        `五行局：${escapeHtml(info.elementalBureau)}`,
        `生年四化：${fourTransformations(chart.fourTransformations)}`
    );
    return ['<td class="center" colspan="2" rowspan="2">', ...lines.map((line) => `<p>${line}</p>`), '</td>'];
}

// 方盤下方：起運與順逆行、有 annualFortune 時的流年段落，以及廟旺陷的用字說明或無法驗證的註明
function summaryLines(chart, brightness) {
    const lines = [`<p>大限：${escapeHtml(chart.majorCycles.startAge)} 歲起運，${escapeHtml(chart.majorCycles.direction)}</p>`];

    const annual = chart.annualFortune;
    if (annual) {
        const current = annual.currentMajorCycle;
        lines.push(
            `<p>流年 ${escapeHtml(annual.year)} ${escapeHtml(annual.yearStemBranch)}（${escapeHtml(annual.ageConvention)} ${escapeHtml(annual.age)}）</p>`,
            '<ul class="annual">',
            `<li>流年命宮：${escapeHtml(annual.fortunePalace)}（本命${escapeHtml(annual.fortunePalaceName)}）</li>`,
            `<li>流年四化：${fourTransformations(annual.fourTransformations)}</li>`,
            current
                ? `<li>所在大限：第 ${escapeHtml(current.cycleNumber)} 限 ${escapeHtml(current.ageRange)} ${escapeHtml(current.palaceName)} ${escapeHtml(current.stemBranch)}</li>`
                : '<li>所在大限：無</li>',
            '</ul>'
        );
    }

    lines.push(`<p class="note">${brightness
        ? '廟旺陷：廟、旺、得（得地）、利、平、不（不得地）、陷'
        : '廟旺陷無法由命盤資料驗證'}</p>`);
    return lines;
}

function render(chart) {
    const brightness = brightnessTable(chart);
    const rows = GRID_LAYOUT.flatMap((row, r) => [
        '<tr>',
        ...row.flatMap((index, c) => {
            if (index !== null) return palaceCell(chart, index, brightness);
            // 中央區域跨 2×2，只在左上角那一格輸出一次
            return r === 1 && c === 1 ? centerCell(chart) : [];
        }),
        '</tr>'
    ]);

    return [
        '<!DOCTYPE html>',
        '<html lang="zh-Hant">',
        '<head>',
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>紫微斗數命盤</title>',
        '<style>',
        STYLE,
        '</style>',
        '</head>',
        '<body>',
        '<main>',
        '<div class="chart-scroll">',
        '<table class="chart">',
        '<tbody>',
        ...rows,
        '</tbody>',
        '</table>',
        '</div>',
        '<div class="summary">',
        ...summaryLines(chart, brightness),
        '</div>',
        '</main>',
        '</body>',
        '</html>'
    ].join('\n') + '\n';
}

function main() {
    const params = parseArgs();
    if (params.help) {
        printUsage();
        process.exit(0);
    }

    let html;
    try {
        html = render(loadChart(readInput(params.input)));
    } catch (error) {
        fail(error.message);
    }

    // 整份 HTML 產生完成後才寫，轉換失敗時不會碰到輸出路徑
    if (params.output === undefined) {
        process.stdout.write(html);
        return;
    }
    try {
        fs.writeFileSync(params.output, html);
    } catch (error) {
        fail(`無法寫入 ${params.output}: ${error.message}`);
    }
}

main();
