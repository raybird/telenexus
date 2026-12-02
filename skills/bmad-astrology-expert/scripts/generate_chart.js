#!/usr/bin/env node
// =============================================================================
// 紫微斗數排盤 CLI (generate_chart.js)
// 用法: node generate_chart.js --year 1980 --month 12 --day 28 --hour 午 --gender male
// =============================================================================

const { calculateZiWeiChartComplete, EarthlyBranches } = require('./cubshuang-engine.js');
const { validateGregorianDate: validateSupportedBirthDate } = require('./lunar-conversion.js');

function printUsage() {
    console.error('用法: node generate_chart.js --year YYYY --month MM --day DD --hour HH [--minute MM] --gender male|female [--location 地點] [--lunar-mode shared] [--target-year YYYY] [--target-date YYYY-MM-DD [--target-hour HH]] [--no-extended]');
    console.error('範例: node generate_chart.js --year 1980 --month 12 --day 28 --hour 11 --minute 45 --gender male --location 台南 --lunar-mode shared --target-year 2026');
    console.error('  出生日期支援範圍為 1900-01-31 至 2049-12-31；--lunar-mode 只接受 shared（legacy 農曆模式已於 v4.0.0 移除）');
    console.error('  iztro 補充運限 (小限/流月/流日/流時/十二神) 預設啟用，掛在 result.extended，主排盤不受影響');
    console.error('  --no-extended    關閉補充運限，輸出純 cubshuang 主盤');
    console.error('  --target-date YYYY-MM-DD  指定 extended 流月/流日/流時的精確日期 (預設為目標年的農曆生日)');
    console.error('  --target-hour HH          指定流時的時辰 (0-23，需搭配 --target-date；未指定時採本命時辰；23 時依晚子時換日算隔日子時)');
    console.error('  --gender 為必填，不提供預設值');
    console.error('  --location 僅原樣回傳於 basicInfo.location，不參與計算（不做經度、時區、真太陽時或日光節約時間校正）');
}

function fail(message) {
    console.error(`錯誤: ${message}`);
    printUsage();
    process.exit(1);
}

function parseArgs() {
    const args = process.argv.slice(2);
    const params = {};
    const allowedKeys = new Set(['year', 'month', 'day', 'hour', 'minute', 'gender', 'location', 'lunar-mode', 'target-year', 'target-date', 'target-hour', 'extended', 'no-extended', 'help']);
    const booleanKeys = new Set(['help', 'extended', 'no-extended']);

    for (let i = 0; i < args.length; i++) {
        const token = args[i];

        if (!token.startsWith('--')) {
            fail(`無效參數格式: ${token}`);
        }

        const key = token.replace('--', '');
        if (!allowedKeys.has(key)) {
            fail(`未知參數: --${key}`);
        }

        if (booleanKeys.has(key)) {
            params[key] = true;
            continue;
        }

        const value = args[i + 1];
        if (value === undefined || value.startsWith('--')) {
            fail(`參數 --${key} 缺少值`);
        }

        params[key] = value;
        i += 1;
    }

    return params;
}

function hourToEarthlyBranch(hour, minute = 0) {
    if (hour === undefined || hour === null || String(hour).trim() === '') {
        throw new Error('缺少必要參數 hour');
    }

    // 如果已經是地支，直接返回
    if (EarthlyBranches.includes(hour)) {
        return hour;
    }

    // 如果是數字，轉換為時辰
    const h = parseInt(hour);
    const m = parseInt(minute) || 0;

    if (!Number.isInteger(h) || h < 0 || h > 23) {
        throw new Error(`無效的 hour 值: ${hour}（應為 0-23 或地支）`);
    }
    if (!Number.isInteger(m) || m < 0 || m > 59) {
        throw new Error(`無效的 minute 值: ${minute}（應為 0-59）`);
    }

    const totalMinutes = h * 60 + m;

    // 時辰對照表 (使用傳統時辰劃分)
    // 子時: 23:00-01:00, 丑時: 01:00-03:00, ...
    const hourBranches = [
        { start: 23 * 60, end: 24 * 60, branch: '子' },
        { start: 0, end: 1 * 60, branch: '子' },
        { start: 1 * 60, end: 3 * 60, branch: '丑' },
        { start: 3 * 60, end: 5 * 60, branch: '寅' },
        { start: 5 * 60, end: 7 * 60, branch: '卯' },
        { start: 7 * 60, end: 9 * 60, branch: '辰' },
        { start: 9 * 60, end: 11 * 60, branch: '巳' },
        { start: 11 * 60, end: 13 * 60, branch: '午' },
        { start: 13 * 60, end: 15 * 60, branch: '未' },
        { start: 15 * 60, end: 17 * 60, branch: '申' },
        { start: 17 * 60, end: 19 * 60, branch: '酉' },
        { start: 19 * 60, end: 21 * 60, branch: '戌' },
        { start: 21 * 60, end: 23 * 60, branch: '亥' }
    ];

    for (const hb of hourBranches) {
        if (totalMinutes >= hb.start && totalMinutes < hb.end) {
            return hb.branch;
        }
    }

    throw new Error(`無法轉換 hour/minute: ${hour}:${minute}`);
}

function parseIntegerParam(name, value, min, max) {
    const normalized = String(value).trim();
    if (!/^\d+$/.test(normalized)) {
        throw new Error(`參數 ${name} 必須是整數`);
    }
    const parsed = parseInt(normalized, 10);
    if (parsed < min || parsed > max) {
        throw new Error(`參數 ${name} 超出範圍 (${min}-${max})`);
    }
    return parsed;
}

function validateDate(year, month, day) {
    const d = new Date(year, month - 1, day);
    const valid = d.getFullYear() === year && d.getMonth() === (month - 1) && d.getDate() === day;
    if (!valid) {
        throw new Error(`無效日期: ${year}-${month}-${day}`);
    }
}

// 解析並驗證 --target-date (YYYY-MM-DD)，回傳正規化字串
function parseTargetDate(value) {
    const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(String(value).trim());
    if (!m) {
        throw new Error('參數 target-date 格式必須為 YYYY-MM-DD');
    }
    const y = parseInt(m[1], 10);
    const mo = parseInt(m[2], 10);
    const d = parseInt(m[3], 10);
    if (y < 1900 || y > 2100) {
        throw new Error('參數 target-date 年份超出範圍 (1900-2100)');
    }
    validateDate(y, mo, d);
    return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function main() {
    try {
        const params = parseArgs();

        if (params.help) {
            printUsage();
            process.exit(0);
        }

        // 驗證必要參數
        if (!params.year || !params.month || !params.day || !params.hour) {
            fail('缺少必要參數（year/month/day/hour）');
        }

        const year = parseIntegerParam('year', params.year, 1900, 2049);
        const month = parseIntegerParam('month', params.month, 1, 12);
        const day = parseIntegerParam('day', params.day, 1, 31);
        const minute = params.minute === undefined ? 0 : parseIntegerParam('minute', params.minute, 0, 59);
        validateDate(year, month, day);
        validateSupportedBirthDate(year, month, day);

        // 性別決定大限順逆，不預設：未提供時明確報錯，避免靜默推估
        const gender = params.gender;
        if (!['male', 'female'].includes(gender)) {
            throw new Error('參數 gender 為必填，且必須是 male 或 female');
        }

        const lunarMode = params['lunar-mode'] || 'shared';
        if (lunarMode !== 'shared') {
            throw new Error('參數 lunar-mode 只接受 shared：legacy 農曆模式已於 v4.0.0 移除');
        }

        const targetYear = params['target-year'] !== undefined
            ? parseIntegerParam('target-year', params['target-year'], 1900, 2100)
            : null;

        const targetDate = params['target-date'] !== undefined
            ? parseTargetDate(params['target-date'])
            : null;

        const targetHour = params['target-hour'] !== undefined
            ? parseIntegerParam('target-hour', params['target-hour'], 0, 23)
            : null;
        if (targetHour !== null && targetDate === null) {
            throw new Error('參數 target-hour 需搭配 target-date 使用');
        }

        if (targetYear !== null && targetDate !== null) {
            const targetDateYear = parseInt(targetDate.slice(0, 4), 10);
            if (targetDateYear !== targetYear) {
                throw new Error('參數 target-year (' + targetYear + ') 必須與 target-date 年份 (' + targetDateYear + ') 一致');
            }
        }

        // 轉換時辰
        const hourBranch = hourToEarthlyBranch(params.hour, minute);
        // 保留原始小時數（若為數字），供 extended 區分早/晚子時
        const originalHour = /^\d+$/.test(String(params.hour).trim())
            ? parseInt(params.hour, 10)
            : null;

        // 構建輸入
        const birthData = {
            year,
            month,
            day,
            hour: hourBranch,
            minute,
            gender,
            location: params.location || '',
            lunarMode,
            targetYear,
            targetDate,
            targetHour,
            originalHour
        };

        // 執行計算（主排盤唯一真理來源：cubshuang-engine）
        const result = calculateZiWeiChartComplete(birthData);

        // 附加 iztro 補充運限（預設啟用，可用 --no-extended 關閉），主排盤輸出不受影響
        const extendedEnabled = !params['no-extended'];
        if (extendedEnabled && result && result.calculationStatus === 'SUCCESS') {
            try {
                const { buildExtended } = require('./iztro-extensions.js');
                result.extended = buildExtended(birthData, result.basicInfo, result.palaceConfiguration);
            } catch (extErr) {
                result.extended = { error: `extended 計算失敗: ${extErr.message}` };
            }
        }

        // 輸出 JSON
        console.log(JSON.stringify(result, null, 2));

        if (!result || result.calculationStatus !== 'SUCCESS') {
            process.exit(1);
        }
    } catch (error) {
        console.error(`錯誤: ${error.message}`);
        process.exit(1);
    }
}

main();
