// =============================================================================
// 排版腳本共用的輸入處理 (chart-render-input.js)
// render_chart_grid.js（文字方盤）與 render_chart_html.js（HTML 命盤）都由這裡讀取並檢查排盤 JSON，
// 兩種輸出對「什麼輸入不排」的判定因此相同。只讀欄位，不做任何命理計算。
// =============================================================================

const fs = require('fs');

const EarthlyBranches = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥'];
const STAR_GROUPS = ['StarA', 'StarB', 'Star6', 'StarC'];
const BRIGHTNESS_VALUES = ['廟', '旺', '得', '利', '平', '不', '陷'];

// 方盤各格對應的 palaceConfiguration 索引（即地支序號），null 為中央區域
const GRID_LAYOUT = [
    [5, 6, 7, 8],
    [4, null, null, 9],
    [3, null, null, 10],
    [2, 1, 0, 11]
];

function readInput(inputPath) {
    try {
        return fs.readFileSync(inputPath === undefined ? 0 : inputPath, 'utf8');
    } catch (error) {
        throw new Error(`無法讀取輸入: ${error.message}`);
    }
}

function requireObject(value, path) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
        throw new Error(`欄位 ${path} 應為物件`);
    }
}

function requireNumber(value, path) {
    if (typeof value !== 'number' || !Number.isFinite(value)) {
        throw new Error(`欄位 ${path} 應為數字`);
    }
}

// 控制字元（換行、Tab、escape 等）會打斷框線，還能插入看似格子內容的行，一律不排
function requireText(value, path, allowEmpty = false) {
    if (typeof value !== 'string' || (value === '' && !allowEmpty)) {
        throw new Error(`欄位 ${path} 應為${allowEmpty ? '' : '非空'}文字`);
    }
    if (/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(value)) {
        throw new Error(`欄位 ${path} 含控制字元（換行、Tab 等），無法排進方盤`);
    }
}

function requireFourTransformations(values, path) {
    requireObject(values, path);
    for (const key of ['L', 'Q', 'K', 'J']) {
        requireText(values[key], `${path}.${key}`);
    }
}

function checkPalace(palace, index) {
    const path = `palaceConfiguration[${index}]`;
    requireObject(palace, path);
    requireText(palace.MangA, `${path}.MangA`);
    // 格子位置以「索引即地支序號」為前提，不成立時不排
    if (palace.MangA[1] !== EarthlyBranches[index]) {
        throw new Error(`${path} 的地支應為 ${EarthlyBranches[index]}`);
    }
    requireText(palace.MangB, `${path}.MangB`);
    requireText(palace.MangC, `${path}.MangC`, true);
    for (const group of STAR_GROUPS) {
        if (!Array.isArray(palace[group])) {
            throw new Error(`欄位 ${path}.${group} 應為陣列`);
        }
        palace[group].forEach((star, i) => requireText(star, `${path}.${group}[${i}]`));
    }
}

function checkMajorCycles(majorCycles) {
    requireObject(majorCycles, 'majorCycles');
    requireNumber(majorCycles.startAge, 'majorCycles.startAge');
    requireText(majorCycles.direction, 'majorCycles.direction');

    const cycles = majorCycles.cycles;
    if (!Array.isArray(cycles) || EarthlyBranches.some((_, index) => !cycles.some((cycle) => cycle && cycle.palaceIndex === index))) {
        throw new Error('majorCycles.cycles 應涵蓋 12 宮');
    }
    cycles.forEach((cycle, i) => {
        requireObject(cycle, `majorCycles.cycles[${i}]`);
        requireText(cycle.ageRange, `majorCycles.cycles[${i}].ageRange`);
    });
}

function checkAnnualFortune(annual) {
    requireObject(annual, 'annualFortune');
    requireNumber(annual.year, 'annualFortune.year');
    requireText(annual.yearStemBranch, 'annualFortune.yearStemBranch');
    requireText(annual.ageConvention, 'annualFortune.ageConvention');
    requireNumber(annual.age, 'annualFortune.age');
    requireText(annual.fortunePalace, 'annualFortune.fortunePalace');
    requireText(annual.fortunePalaceName, 'annualFortune.fortunePalaceName');
    requireFourTransformations(annual.fourTransformations, 'annualFortune.fourTransformations');

    // 流年不在任何大限的歲數範圍內時為 null
    const current = annual.currentMajorCycle;
    if (current !== null) {
        requireObject(current, 'annualFortune.currentMajorCycle');
        requireNumber(current.cycleNumber, 'annualFortune.currentMajorCycle.cycleNumber');
        requireText(current.ageRange, 'annualFortune.currentMajorCycle.ageRange');
        requireText(current.palaceName, 'annualFortune.currentMajorCycle.palaceName');
        requireText(current.stemBranch, 'annualFortune.currentMajorCycle.stemBranch');
    }
}

// 解析並檢查排盤 JSON。方盤會印出來的每個欄位都要存在且型別正確，任何一項不符就丟出錯誤，不補值。
// 這裡只檢查排版用得到的欄位，不是輸出 schema 的完整驗證。
function loadChart(text) {
    if (text.trim() === '') {
        throw new Error('沒有輸入（排盤腳本可能已失敗）');
    }

    let chart;
    try {
        chart = JSON.parse(text);
    } catch (error) {
        throw new Error('輸入不是有效的 JSON');
    }

    if (!chart || chart.calculationStatus !== 'SUCCESS') {
        const status = chart ? chart.calculationStatus : chart;
        const detail = chart && chart.errorMessage ? `：${chart.errorMessage}` : '';
        throw new Error(`排盤未成功（calculationStatus: ${status}）${detail}`);
    }

    const palaces = chart.palaceConfiguration;
    if (!Array.isArray(palaces) || palaces.length !== 12) {
        throw new Error('palaceConfiguration 應有 12 宮');
    }
    palaces.forEach(checkPalace);

    const info = chart.basicInfo;
    requireObject(info, 'basicInfo');
    for (const key of ['solarDate', 'lunarDate', 'gender', 'lifePalace', 'bodyPalace', 'elementalBureau']) {
        requireText(info[key], `basicInfo.${key}`);
    }
    requireText(info.location, 'basicInfo.location', true);

    requireFourTransformations(chart.fourTransformations, 'fourTransformations');
    checkMajorCycles(chart.majorCycles);
    if (chart.annualFortune !== undefined) {
        checkAnnualFortune(chart.annualFortune);
    }

    return chart;
}

function parseStar(raw) {
    const match = /^(.+?)(?:\[(.)\])?$/.exec(raw);
    return { name: match[1], mark: match[2] };
}

function brightnessKey(raw, index) {
    return `${parseStar(raw).name}@${EarthlyBranches[index]}`;
}

// 主星的廟旺陷，取自 extended.starBrightness：「星名@地支」→ 亮度。
// extended 不存在、計算失敗、未通過一致性檢查，或有主星查不到同地支的合法亮度時回傳 null，整張盤都不顯示。
function brightnessTable(chart) {
    const extended = chart.extended;
    if (!extended || extended.error) return null;
    if (!extended._consistencyCheck || extended._consistencyCheck.match !== true) return null;
    if (!Array.isArray(extended.starBrightness)) return null;

    const table = new Map(extended.starBrightness.map((item) => [`${item.star}@${item.branch}`, item.brightness]));
    const complete = chart.palaceConfiguration.every((palace, index) =>
        palace.StarA.every((raw) => BRIGHTNESS_VALUES.includes(table.get(brightnessKey(raw, index)))));
    return complete ? table : null;
}

module.exports = {
    STAR_GROUPS,
    GRID_LAYOUT,
    readInput,
    loadChart,
    parseStar,
    brightnessKey,
    brightnessTable
};
