// =============================================================================
// iztro 擴充功能 adapter (iztro-extensions.js)
//
// 角色定位：
//   - 「補充功能」來源，非主排盤真理來源。
//   - 主排盤唯一真理來源仍是 cubshuang-engine.js。
//   - 本檔提供 cubshuang 沒有的能力：小限、流月、流日、流時、
//     長生/博士/將前/歲前十二神等，統一掛在輸出的 extended.* 命名空間下。
//
// 設計約束：
//   - 零工具鏈：直接 require vendored UMD 單檔，不需 npm install / node_modules。
//   - 非侵入：extended 預設啟用但只附加 result.extended，主排盤輸出完全不變；
//     可用 --no-extended 關閉以取得純 cubshuang 主盤（byte-identical 舊輸出）。
//     extended 本身為確定性：同輸入產生同 extended（已驗證）。
//
// vendored 來源與升級方式見：vendor/iztro/UPGRADE.md
// =============================================================================

// --- self shim：UMD bundle 以 self 為全域物件，Node 沒有 self ---
if (typeof self === 'undefined') {
    global.self = global;
}

const iztro = require('./vendor/iztro/iztro.min.js');
const { birthDateForDayDivide, solarToLunar } = require('./lunar-conversion.js');

// 年界與主盤一致：春節換年（不依賴 iztro 預設值）
iztro.astro.config({ yearDivide: 'normal' });

// 地支 → iztro timeIndex 對照（0=早子, 1=丑, ..., 6=午, ..., 11=亥）
// 晚子時不使用 iztro 的 12（晚子）：iztro 本命盤的晚子換日只推進日數、不推進月份與閏月分界（2.5.8 與 2.6.1 實測皆同；2.6.1 只修正運限查詢），
// 月底與閏月後半會與隔日早子時不一致。改由 buildExtended 先換成隔日，再以早子時(0)計算，與主盤同一日期。
const BRANCH_TO_TIME_INDEX = {
    '子': 0, '丑': 1, '寅': 2, '卯': 3, '辰': 4, '巳': 5,
    '午': 6, '未': 7, '申': 8, '酉': 9, '戌': 10, '亥': 11
};
const EARTHLY_BRANCHES = Object.keys(BRANCH_TO_TIME_INDEX);

// iztro 提供廟旺陷的星曜：十四主星與文昌、文曲、擎羊、陀羅、火星、鈴星
const BRIGHTNESS_STARS = [
    '紫微', '天機', '太陽', '武曲', '天同', '廉貞', '天府', '太陰', '貪狼', '巨門', '天相', '天梁', '七殺', '破軍',
    '文昌', '文曲', '擎羊', '陀羅', '火星', '鈴星'
];

const IZTRO_VERSION = (() => {
    try {
        return require('./vendor/iztro/package.json').version;
    } catch (e) {
        return 'unknown';
    }
})();

/**
 * 解析 iztro 需要的 timeIndex。
 * @param {string} hourBranch 地支字（cubshuang 已轉換）
 */
function resolveTimeIndex(hourBranch) {
    const idx = BRANCH_TO_TIME_INDEX[hourBranch];
    if (idx === undefined) {
        throw new Error(`無法將地支「${hourBranch}」對映為 iztro timeIndex`);
    }
    return idx;
}

const HEAVENLY_STEMS = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸'];

/**
 * target-year 的運限錨點：目標農曆年的農曆生日（國曆日期，YYYY-MM-DD）。
 * 以國曆生日當錨點時，春節前出生者會落在前一個農曆年，流年與主盤 annualFortune 不一致。
 * 閏月生日取同月份的一般月；目標年該月只有 29 天時，三十日生日取二十九日。
 */
function lunarBirthdayInYear(birthData, targetYear) {
    const chartDate = birthDateForDayDivide(birthData.year, birthData.month, birthData.day, birthData.originalHour);
    const lunar = solarToLunar(chartDate.year, chartDate.month, chartDate.day);
    const days = lunar.lunarDay === 30 ? [30, 29] : [lunar.lunarDay];
    for (const day of days) {
        try {
            const solar = iztro.astro.byLunar(`${targetYear}-${lunar.lunarMonth}-${day}`, 0, '男', false, true, 'zh-TW').solarDate;
            const [y, m, d] = solar.split('-').map(Number);
            return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
        } catch (error) {
            if (day === days[days.length - 1]) throw error;
        }
    }
}

function gender2cn(gender) {
    return gender === 'female' ? '女' : '男';
}

/** 將 iztro 運限 scope（decadal/yearly/...）萃取為精簡物件 */
function pickScope(scope) {
    if (!scope) return null;
    const out = {};
    if (scope.index !== undefined) out.index = scope.index;
    if (scope.heavenlyStem !== undefined) out.heavenlyStem = scope.heavenlyStem;
    if (scope.earthlyBranch !== undefined) out.earthlyBranch = scope.earthlyBranch;
    if (scope.nominalAge !== undefined) out.nominalAge = scope.nominalAge;
    if (Array.isArray(scope.palaceNames)) out.palaceNames = scope.palaceNames;
    if (Array.isArray(scope.mutagen)) out.mutagen = scope.mutagen;
    // 流耀（運限動星）若存在則保留名稱
    if (Array.isArray(scope.stars)) {
        out.stars = scope.stars.map((cell) =>
            Array.isArray(cell) ? cell.map((s) => s.name || s) : cell
        );
    }
    return out;
}

/**
 * 產生 extended 補充資料。
 * @param {object} birthData generate_chart.js 構建的 birthData
 *   { year, month, day, hour(地支), minute, gender, originalHour?, targetYear?, targetDate? }
 * @param {object|null} cubBasicInfo cubshuang 的 basicInfo，用於一致性檢查
 * @param {Array|null} cubPalaces cubshuang 的 palaceConfiguration，用於比對紫微位置（反映出生日）
 * @returns {object} extended
 */
function buildExtended(birthData, cubBasicInfo, cubPalaces) {
    // 晚子時換日：與主盤相同，以隔日早子時排盤
    const chartDate = birthDateForDayDivide(birthData.year, birthData.month, birthData.day, birthData.originalHour);
    const solarDateStr = `${chartDate.year}-${chartDate.month}-${chartDate.day}`;
    const timeIndex = resolveTimeIndex(birthData.hour);
    const genderCn = gender2cn(birthData.gender);

    const chart = iztro.astro.bySolar(solarDateStr, timeIndex, genderCn, true, 'zh-TW');

    // --- 一致性檢查：iztro 自算命盤 vs cubshuang 主盤 ---
    const consistency = { available: false };
    if (cubBasicInfo) {
        const cubLifeBranch = String(cubBasicInfo.lifePalace || '').slice(-1);
        const cubBodyBranch = String(cubBasicInfo.bodyPalace || '').slice(-1);
        const lifeMatch = cubLifeBranch === chart.earthlyBranchOfSoulPalace;
        const bodyMatch = cubBodyBranch === chart.earthlyBranchOfBodyPalace;
        const elementMatch = cubBasicInfo.elementalBureau === chart.fiveElementsClass;
        consistency.available = true;
        consistency.lifePalaceBranch = { cubshuang: cubLifeBranch, iztro: chart.earthlyBranchOfSoulPalace, match: lifeMatch };
        consistency.bodyPalaceBranch = { cubshuang: cubBodyBranch, iztro: chart.earthlyBranchOfBodyPalace, match: bodyMatch };
        consistency.fiveElementsClass = { cubshuang: cubBasicInfo.elementalBureau, iztro: chart.fiveElementsClass, match: elementMatch };
        consistency.match = lifeMatch && bodyMatch && elementMatch;

        // 紫微位置由五行局與農曆日決定，可揭露「日」的差異（命身宮與五行局無法反映）
        if (Array.isArray(cubPalaces)) {
            const cubZiweiIndex = cubPalaces.findIndex((p) => (p.StarA || []).some((s) => s.startsWith('紫微')));
            const cubZiwei = cubZiweiIndex >= 0 ? EARTHLY_BRANCHES[cubZiweiIndex] : null;
            const iztroPalace = chart.palaces.find((p) => p.majorStars.some((s) => s.name === '紫微'));
            const iztroZiwei = iztroPalace ? iztroPalace.earthlyBranch : null;
            const ziweiMatch = cubZiwei !== null && cubZiwei === iztroZiwei;
            consistency.ziweiBranch = { cubshuang: cubZiwei, iztro: iztroZiwei, match: ziweiMatch };
            consistency.match = consistency.match && ziweiMatch;
        }
    }

    // --- 星曜廟旺陷：僅收錄兩引擎位置一致的星，確保亮度對應主盤同一宮位 ---
    let starBrightness = null;
    if (Array.isArray(cubPalaces)) {
        const cubBranchOf = {};
        cubPalaces.forEach((p, i) => {
            ['StarA', 'StarB', 'StarC', 'Star6'].forEach((key) => (p[key] || []).forEach((s) => {
                cubBranchOf[s.replace(/\[.\]$/, '')] = EARTHLY_BRANCHES[i];
            }));
        });
        const iztroStarOf = {};
        chart.palaces.forEach((p) => [...p.majorStars, ...p.minorStars].forEach((s) => {
            iztroStarOf[s.name] = { branch: p.earthlyBranch, brightness: s.brightness || '' };
        }));
        const mismatches = [];
        starBrightness = [];
        BRIGHTNESS_STARS.forEach((name) => {
            const cubBranch = cubBranchOf[name] || null;
            const iztroStar = iztroStarOf[name] || null;
            if (!cubBranch || !iztroStar || cubBranch !== iztroStar.branch) {
                mismatches.push({ star: name, cubshuang: cubBranch, iztro: iztroStar ? iztroStar.branch : null });
                return;
            }
            if (iztroStar.brightness) {
                starBrightness.push({ star: name, branch: cubBranch, brightness: iztroStar.brightness });
            }
        });
        if (consistency.available) {
            consistency.starPositions = { checked: BRIGHTNESS_STARS.length, mismatches, match: mismatches.length === 0 };
            consistency.match = consistency.match && mismatches.length === 0;
        }
    }

    // --- 本命十二神（長生/博士/將前/歲前）+ 小限年齡 ---
    const natalSpirits = chart.palaces.map((p) => ({
        branch: p.earthlyBranch,
        palaceName: p.name,
        changsheng12: p.changsheng12,   // 長生十二神
        boshi12: p.boshi12,             // 博士十二神
        jiangqian12: p.jiangqian12,     // 將前十二神
        suiqian12: p.suiqian12,         // 歲前十二神
        ages: p.ages                    // 該宮對應的小限歲數
    }));

    const extended = {
        engine: `iztro@${IZTRO_VERSION} (vendored UMD)`,
        role: 'supplementary-only; main chart authority is cubshuang-engine.js',
        _consistencyCheck: consistency,
        natalSpirits: natalSpirits
    };
    if (starBrightness) {
        extended.starBrightness = starBrightness;
    }

    // --- 運限（小限/流年/流月/流日/流時/流耀）：指定 targetDate 或 targetYear 時計算 ---
    // 參考日優先序：targetDate（精確日）> targetYear 的農曆生日（年層級錨點）。
    if (birthData.targetDate || birthData.targetYear) {
        const refDateStr = birthData.targetDate
            ? birthData.targetDate
            : lunarBirthdayInYear(birthData, birthData.targetYear);
        const refSource = birthData.targetDate ? 'target-date (精確日)' : 'target-year 的農曆生日';

        // 流時時辰：--target-hour 指定查詢時辰（23 時依晚子時換日算隔日子時）；未指定時採本命時辰
        let horoscopeDate = refDateStr;
        let horoscopeTimeIndex = timeIndex;
        let referenceHour = { hour: null, branch: birthData.hour, source: '本命時辰' };
        if (Number.isInteger(birthData.targetHour)) {
            if (birthData.targetHour === 23) {
                const [refYear, refMonth, refDay] = refDateStr.split('-').map(Number);
                const next = new Date(Date.UTC(refYear, refMonth - 1, refDay + 1));
                horoscopeDate = `${next.getUTCFullYear()}-${String(next.getUTCMonth() + 1).padStart(2, '0')}-${String(next.getUTCDate()).padStart(2, '0')}`;
                horoscopeTimeIndex = 0;
            } else {
                horoscopeTimeIndex = Math.floor((birthData.targetHour + 1) / 2) % 12;
            }
            referenceHour = { hour: birthData.targetHour, branch: EARTHLY_BRANCHES[horoscopeTimeIndex], source: 'target-hour' };
        }

        const h = chart.horoscope(horoscopeDate, horoscopeTimeIndex);
        extended.horoscope = {
            referenceDate: horoscopeDate,
            referenceSource: refSource,
            referenceHour,
            note: '流月/流日/流時 反映 referenceDate；流時依 referenceHour（未指定 --target-hour 時為本命時辰；--target-hour 23 依晚子時換日規則算隔日子時）',
            decadal: pickScope(h.decadal),   // 大限（與主盤 majorCycles 對照用）
            minorYear: pickScope(h.age),     // 小限
            yearly: pickScope(h.yearly),     // 流年
            monthly: pickScope(h.monthly),   // 流月
            daily: pickScope(h.daily),       // 流日
            hourly: pickScope(h.hourly)      // 流時
        };

        // 流年干支須與主盤 annualFortune（target-year）一致；target-date 早於該年春節時會落在前一農曆年
        if (birthData.targetYear && consistency.available) {
            const expected = HEAVENLY_STEMS[(birthData.targetYear - 4) % 10] + EARTHLY_BRANCHES[(birthData.targetYear - 4) % 12];
            const actual = `${h.yearly.heavenlyStem}${h.yearly.earthlyBranch}`;
            consistency.horoscopeYear = { cubshuang: expected, iztro: actual, match: expected === actual };
            consistency.match = consistency.match && expected === actual;
        }
    }

    return extended;
}

module.exports = {
    buildExtended,
    resolveTimeIndex,
    BRANCH_TO_TIME_INDEX,
    IZTRO_VERSION
};
