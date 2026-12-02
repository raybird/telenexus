#!/usr/bin/env node
// =============================================================================
// 方盤排版 CLI (render_chart_grid.js)
// 把 generate_chart.js 輸出的 JSON 排成傳統 4×4 方盤。只排版，不做任何命理計算。
// 用法: node generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male | node render_chart_grid.js
//       node render_chart_grid.js --input chart.json
// =============================================================================

const { STAR_GROUPS, GRID_LAYOUT, readInput, loadChart, parseStar, brightnessKey, brightnessTable } = require('./chart-render-input');

// 格子內寬（半形字寬）；中央區域合併 2×2，含中間那條框線的位置
const CELL_WIDTH = 18;
const CENTER_WIDTH = CELL_WIDTH * 2 + 1;

function printUsage() {
    console.error('用法: node generate_chart.js <出生參數> | node render_chart_grid.js');
    console.error('      node render_chart_grid.js --input chart.json');
    console.error('  輸入為 generate_chart.js 的 JSON；未指定 --input 時讀取標準輸入');
    console.error('  只排版，不做命理計算；輸入不是成功的排盤結果時以非 0 結束，不輸出方盤');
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
        } else {
            fail(`未知參數: ${token}`);
        }
    }

    return params;
}

// 顯示寬度：全形字 2 欄，其餘 1 欄
function charWidth(ch) {
    const cp = ch.codePointAt(0);
    const wide = (cp >= 0x1100 && cp <= 0x115f) || (cp >= 0x2e80 && cp <= 0xa4cf) ||
        (cp >= 0xac00 && cp <= 0xd7a3) || (cp >= 0xf900 && cp <= 0xfaff) ||
        (cp >= 0xfe30 && cp <= 0xfe4f) || (cp >= 0xff00 && cp <= 0xff60) ||
        (cp >= 0xffe0 && cp <= 0xffe6);
    return wide ? 2 : 1;
}

function displayWidth(text) {
    return Array.from(text).reduce((sum, ch) => sum + charWidth(ch), 0);
}

function pad(text, width) {
    const space = width - displayWidth(text);
    if (space < 0) {
        throw new Error(`「${text}」超過 ${width} 欄，無法排進方盤`);
    }
    return text + ' '.repeat(space);
}

// 逐字換行，用於長度不受控的文字（出生地）
function wrapText(text, width) {
    const lines = [];
    let current = '';
    for (const ch of Array.from(text)) {
        if (displayWidth(current) + charWidth(ch) > width) {
            lines.push(current);
            current = '';
        }
        current += ch;
    }
    lines.push(current);
    return lines;
}

function fourTransformations(values) {
    return `${values.L}祿 ${values.Q}權 ${values.K}科 ${values.J}忌`;
}

// 以半形空白分隔的項目，一行放不下時在項目之間換行，項目本身不拆開
function wrapItems(items, width) {
    const lines = [];
    for (const item of items) {
        const last = lines[lines.length - 1];
        if (last !== undefined && displayWidth(last) + 1 + displayWidth(item) <= width) {
            lines[lines.length - 1] = `${last} ${item}`;
        } else {
            lines.push(item);
        }
    }
    return lines;
}

// 「天同[忌]」→「天同化忌」；有亮度時為「天同(陷)化忌」
function formatStar(raw, brightness) {
    const star = parseStar(raw);
    return star.name + (brightness ? `(${brightness})` : '') + (star.mark ? `化${star.mark}` : '');
}

// 一格的內容，不含固定在最後一行的大限
function cellLines(chart, index, brightness) {
    const palace = chart.palaceConfiguration[index];
    const title = palace.MangB.replace(/[【】]/g, '') + (palace.MangC ? '〔身〕' : '');
    const lines = [palace.MangA, title];

    // 主星一行一顆；其餘三組各自從新的一行開始
    lines.push(...palace.StarA.map((raw) => formatStar(raw, brightness && brightness.get(brightnessKey(raw, index)))));
    for (const group of STAR_GROUPS.slice(1)) {
        lines.push(...wrapItems(palace[group].map((raw) => formatStar(raw)), CELL_WIDTH));
    }
    return lines;
}

function centerLines(chart) {
    const info = chart.basicInfo;
    const lines = [
        `公曆：${info.solarDate}`,
        `農曆：${info.lunarDate}`,
        `性別：${info.gender}`
    ];
    if (info.location) {
        lines.push(...wrapText(`出生地：${info.location}`, CENTER_WIDTH));
    }
    lines.push(
        `命宮：${info.lifePalace}`,
        `身宮：${info.bodyPalace}`,
        `五行局：${info.elementalBureau}`,
        `生年四化：${fourTransformations(chart.fourTransformations)}`
    );
    return lines;
}

function majorCycleLine(chart, index) {
    return `大限 ${chart.majorCycles.cycles.find((cycle) => cycle.palaceIndex === index).ageRange}`;
}

// 方盤下方：起運與順逆行、有 annualFortune 時的流年段落，以及廟旺陷的用字說明或無法驗證的註明
function footerLines(chart, brightness) {
    const lines = [`大限：${chart.majorCycles.startAge} 歲起運，${chart.majorCycles.direction}`];

    const annual = chart.annualFortune;
    if (annual) {
        const current = annual.currentMajorCycle;
        lines.push(
            `流年 ${annual.year} ${annual.yearStemBranch}（${annual.ageConvention} ${annual.age}）`,
            `  流年命宮：${annual.fortunePalace}（本命${annual.fortunePalaceName}）`,
            `  流年四化：${fourTransformations(annual.fourTransformations)}`,
            current
                ? `  所在大限：第 ${current.cycleNumber} 限 ${current.ageRange} ${current.palaceName} ${current.stemBranch}`
                : '  所在大限：無'
        );
    }

    lines.push(brightness
        ? '廟旺陷：廟、旺、得（得地）、利、平、不（不得地）、陷'
        : '廟旺陷無法由命盤資料驗證');
    return lines;
}

function padLines(lines, height) {
    return lines.concat(Array(height - lines.length).fill(''));
}

function render(chart) {
    const brightness = brightnessTable(chart);
    const cells = GRID_LAYOUT.map((row) => row.map((index) => (index === null ? null : cellLines(chart, index, brightness))));
    // 每排的高度以內容最多的格子為準，再加上最後一行的大限
    const heights = cells.map((row) => Math.max(...row.filter(Boolean).map((lines) => lines.length)) + 1);

    // 中央區域跨中間兩排與其間的分隔行；放不下時加高這兩排
    const center = centerLines(chart);
    const shortage = center.length - (heights[1] + 1 + heights[2]);
    if (shortage > 0) {
        heights[1] += Math.ceil(shortage / 2);
        heights[2] += Math.floor(shortage / 2);
    }
    const centerHeight = heights[1] + 1 + heights[2];
    const top = Math.floor((centerHeight - center.length) / 2);
    const centerRows = Array(top).fill('').concat(padLines(center, centerHeight - top));

    const bar = '─'.repeat(CELL_WIDTH);
    const out = [`┌${bar}┬${bar}┬${bar}┬${bar}┐`];
    let centerRow = 0;

    GRID_LAYOUT.forEach((row, r) => {
        const columns = cells[r].map((lines, c) => lines &&
            padLines(lines, heights[r] - 1).concat(majorCycleLine(chart, row[c])));
        for (let line = 0; line < heights[r]; line++) {
            if (row[1] !== null) {
                out.push('│' + columns.map((lines) => pad(lines[line], CELL_WIDTH)).join('│') + '│');
            } else {
                out.push('│' + pad(columns[0][line], CELL_WIDTH) + '│' + pad(centerRows[centerRow++], CENTER_WIDTH) +
                    '│' + pad(columns[3][line], CELL_WIDTH) + '│');
            }
        }
        if (r === 0) out.push(`├${bar}┼${bar}┴${bar}┼${bar}┤`);
        if (r === 1) out.push(`├${bar}┤${pad(centerRows[centerRow++], CENTER_WIDTH)}├${bar}┤`);
        if (r === 2) out.push(`├${bar}┼${bar}┬${bar}┼${bar}┤`);
    });
    out.push(`└${bar}┴${bar}┴${bar}┴${bar}┘`);
    out.push(...footerLines(chart, brightness));

    return out.join('\n') + '\n';
}

function main() {
    const params = parseArgs();
    if (params.help) {
        printUsage();
        process.exit(0);
    }

    try {
        process.stdout.write(render(loadChart(readInput(params.input))));
    } catch (error) {
        fail(error.message);
    }
}

main();
