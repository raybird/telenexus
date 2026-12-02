#!/usr/bin/env node
const { solarToLunar: sharedSolarToLunar, birthDateForDayDivide } = require('./lunar-conversion.js');

// =============================================================================
// 紫微斗數排盤計算引擎 (cubshuang-engine.js)
// 完全對準 cubshuang/ZiWeiDouShu v5 demo 頁面實現
// 版本: 2.9.0
// 來源: https://github.com/cubshuang/ZiWeiDouShu
// Demo 頁面: https://cubshuang.github.io/ZiWeiDouShu/
// 授權: MIT License
// =============================================================================

// 基礎數據定義
var YinYang = ["陽", "陰"];
var HeavenlyStems = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"];
var EarthlyBranches = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
var Palace = ["【命宮】", "【父母宮】", "【福德宮】", "【田宅宮】", "【官祿宮】", "【交友宮】", "【遷移宮】", "【疾厄宮】", "【財帛宮】", "【子女宮】", "【夫妻宮】", "【兄弟宮】", "【身】"];
var FiveElements = ["水二局", "火六局", "土五局", "木三局", "金四局"];
// 五行局起運歲數: 水二局→2, 火六局→6, 土五局→5, 木三局→3, 金四局→4
var FiveEleStartAge = [2, 6, 5, 3, 4];

// 星曜名稱定義
var StarM_A14 = ["紫微", "天機", "太陽", "武曲", "天同", "廉貞", "天府", "太陰", "貪狼", "巨門", "天相", "天梁", "七殺", "破軍"];
var StarM_A07 = ["文昌", "文曲", "左輔", "右弼", "天魁", "天鉞", "祿存"];
var StarM_S04 = ["化祿", "化權", "化科", "化忌"];
var StarM_B06 = ["擎羊", "陀羅", "火星", "鈴星", "天空", "地劫"];
var StarO_S05 = ["天馬", "龍池", "鳳閣", "紅鸞", "天喜"];

// 五行局表
var FiveEleTable = [
    [1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 0, 0, 1, 1, 2, 2, 3, 3, 4], // 水二局
    [9, 6, 11, 4, 1, 2, 10, 7, 0, 5, 2, 3, 11, 8, 1, 6, 3, 4, 0, 9, 2, 7, 4, 5, 1, 10, 3, 8, 5, 6], // 火六局
    [6, 11, 4, 1, 2, 7, 0, 5, 2, 3, 8, 1, 6, 3, 4, 9, 2, 7, 4, 5, 10, 3, 8, 5, 6, 11, 4, 9, 6, 7], // 土五局
    [4, 1, 2, 5, 2, 3, 6, 3, 4, 7, 4, 5, 8, 5, 6, 9, 6, 7, 10, 7, 8, 11, 8, 9, 0, 9, 10, 1, 10, 11], // 木三局
    [11, 4, 1, 2, 0, 5, 2, 3, 1, 6, 3, 4, 2, 7, 4, 5, 3, 8, 5, 6, 4, 9, 6, 7, 5, 10, 7, 8, 6, 11]  // 金四局
];

var FiveEleArr = [[0, 1, 3, 2, 4, 1], [1, 2, 4, 3, 0, 2], [2, 3, 0, 4, 1, 3], [3, 4, 1, 0, 2, 4], [4, 0, 2, 1, 3, 0]];

// 主星安星表
var Star_A14 = [
    [[0], [], [13], [], [5, 6], [7], [8], [4, 9], [3, 10], [2, 11], [12], [1]],
    [[1], [0, 13], [], [6], [7], [5, 8], [9], [10], [4, 11], [3, 12], [2], []],
    [[13], [1], [0, 6], [7], [8], [9], [5, 10], [11], [12], [10], [3], [2]],
    [[2], [6], [1, 7], [0, 8], [9], [10], [11], [5, 12], [], [], [4], [3, 13]],
    [[3, 6], [2, 7], [8], [1, 9], [0, 10], [11], [12], [], [5], [], [13], [4]],
    [[4, 7], [3, 8], [2, 9], [10], [1, 10], [0, 12], [], [], [], [5, 13], [], [6]],
    [[8], [4, 9], [3, 10], [2, 11], [12], [1], [0], [], [13], [], [5, 6], [7]],
    [[9], [10], [4, 11], [3, 12], [2], [], [1], [0, 13], [], [6], [7], [5, 8]],
    [[5, 10], [11], [12], [10], [3], [2], [13], [1], [0, 6], [7], [8], [9]],
    [[11], [5, 12], [], [], [4], [3, 13], [2], [6], [1, 7], [0, 8], [9], [10]],
    [[12], [], [5], [], [13], [4], [3, 6], [2, 7], [8], [1, 9], [0, 10], [11]],
    [[], [], [], [5, 13], [], [6], [4, 7], [3, 8], [2, 9], [10], [1, 10], [0, 12]]
];

// 紫微星系安星表
var Star_Z06 = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    [11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    [9, 10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8],
    [8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6, 7],
    [7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6],
    [4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3],
    [4, 3, 2, 1, 0, 11, 10, 9, 8, 7, 6, 5]
];

// 天府星系安星表
var Star_T08 = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0],
    [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1],
    [3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2],
    [4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3],
    [5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4],
    [6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5],
    [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
];

// 輔星安星表
var Star_G07 = [
    [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 11], // 文昌
    [4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3], // 文曲
    [4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3], // 左輔
    [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 11], // 右弼
    [1, 0, 11, 11, 1, 0, 1, 6, 3, 3],     // 天魁
    [7, 8, 9, 9, 7, 8, 7, 2, 5, 5],       // 天鉞
    [2, 3, 5, 6, 5, 6, 8, 9, 11, 0]       // 祿存
];

// 四化星表
var Star_S04 = [
    [StarM_A14[5], StarM_A14[1], StarM_A14[4], StarM_A14[7], StarM_A14[8], StarM_A14[3], StarM_A14[2], StarM_A14[9], StarM_A14[11], StarM_A14[13]], // 化祿
    [StarM_A14[13], StarM_A14[11], StarM_A14[1], StarM_A14[4], StarM_A14[7], StarM_A14[8], StarM_A14[3], StarM_A14[2], StarM_A14[0], StarM_A14[9]], // 化權
    [StarM_A14[3], StarM_A14[0], StarM_A07[0], StarM_A14[1], StarM_A07[3], StarM_A14[11], StarM_A14[7], StarM_A07[1], StarM_A07[2], StarM_A14[7]], // 化科
    [StarM_A14[2], StarM_A14[7], StarM_A14[5], StarM_A14[9], StarM_A14[1], StarM_A07[1], StarM_A14[4], StarM_A07[0], StarM_A14[3], StarM_A14[8]]  // 化忌
];

// 煞星安星表
var Star_B06 = [
    [3, 4, 6, 7, 6, 7, 9, 10, 0, 1], // 擎羊
    [1, 2, 4, 5, 4, 5, 7, 8, 10, 11], // 陀羅
    [[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1], [3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0], [9, 10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8]], // 火星
    [[10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2], [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]], // 鈴星
    [11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0], // 天空
    [11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]  // 地劫
];

// 雜曜安星表
var Star_OS5 = [
    [2, 11, 8, 5, 2, 11, 8, 5, 2, 11, 8, 5], // 天馬
    [4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3],  // 龍池
    [10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9],  // 鳳閣
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0],  // 紅鸞
    [7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6]   // 天喜
];

// =============================================================================
// 核心計算函數 - 完全對準 cubshuang/ZiWeiDouShu 原始實現
// =============================================================================

// 農曆日期一律取自 lunar-conversion.js（1901-2049 與香港天文台對照表逐日一致）；
// cubshuang 原始的 legacy 農曆轉換已於 v4.0.0 移除
function assertSharedLunarMode(lunarMode) {
    if (lunarMode !== undefined && lunarMode !== 'shared') {
        throw new Error(`lunarMode "${lunarMode}" 不受支援：legacy 農曆模式已於 v4.0.0 移除，僅支援 shared`);
    }
}

// 排盤各步驟的中間結果集中於 state 物件，於函式間明確傳遞，不使用模組層級可變狀態
function computeZiWeiState(y_Solar, m_Solar, d_Solar, h_Solar, g_Solar, options) {
    assertSharedLunarMode(options && options.lunarMode);
    var sharedLunar = sharedSolarToLunar(y_Solar, m_Solar, d_Solar);
    var lunar = {
        y: sharedLunar.lunarYear,
        m: sharedLunar.lunarMonth,
        d: sharedLunar.lunarDay,
        l: sharedLunar.isLeapMonth ? 1 : 0
    };

    // 年干支以農曆年為準；國曆 1/1 至春節前仍屬前一農曆年
    var y = HeavenlyStems[(lunar.y - 4) % 10] + EarthlyBranches[(lunar.y - 4) % 12];
    var m = lunar.m;
    // 閏月以 15 日為界：16 日起按下個月排盤（與 iztro fixLeap 一致）
    if (lunar.l && lunar.d > 15) m = m % 12 + 1;

    var state = {
        lunar: lunar,
        y: y,
        m: m,
        d: lunar.d,
        h: h_Solar,
        g: g_Solar,
        y1Pos: HeavenlyStems.indexOf(y.substring(0, 1)),
        y2Pos: EarthlyBranches.indexOf(y.substring(1, 2)),
        hPos: EarthlyBranches.indexOf(h_Solar)
    };

    setZiwei(state);
    state.palaces = stepSetStar(state);

    return state;
}

// 對外介面維持不變：回傳十二宮
function computeZiWei(y_Solar, m_Solar, d_Solar, h_Solar, g_Solar, options) {
    return computeZiWeiState(y_Solar, m_Solar, d_Solar, h_Solar, g_Solar, options).palaces;
}


// 命宮、身宮、五行局與紫微位置
function setZiwei(state) {
    var hPos = state.hPos, m = state.m, d = state.d, y1Pos = state.y1Pos;

    var l = EarthlyBranches[((12 - hPos) + 1 + m * 1.0) % 12];
    var lPos = EarthlyBranches.indexOf(l);

    var b = EarthlyBranches[(12 - ((22 - hPos) + 1 - m * 1.0) % 12) % 12];
    var bPos = EarthlyBranches.indexOf(b);

    var f = FiveElements[FiveEleArr[y1Pos % 5][((lPos - (lPos % 2 == 0 ? 0 : 1)) / 2) % 6]];
    var fIndex = FiveElements.indexOf(f);

    var z = EarthlyBranches[FiveEleTable[fIndex][d - 1]];
    var zPos = EarthlyBranches.indexOf(z);

    state.l = l;
    state.lPos = lPos;
    state.b = b;
    state.bPos = bPos;
    state.f = f;
    state.fIndex = fIndex;
    state.z = z;
    state.zPos = zPos;
}

// 安星並組出十二宮
function stepSetStar(state) {
    var m = state.m, hPos = state.hPos, y1Pos = state.y1Pos, y2Pos = state.y2Pos;
    var lPos = state.lPos, bPos = state.bPos, zPos = state.zPos;

    var s14 = Star_A14[zPos];
    var sZ06 = getStarArr(Star_Z06, 7, zPos);
    var sT08 = getStarArr(Star_T08, 8, sZ06[6]);

    var sG07 = getStarArrByPosArr(Star_G07, 7, [hPos, hPos, m - 1, m - 1, y1Pos, y1Pos, y1Pos]);

    var sS04 = getStarArr(Star_S04, 4, y1Pos);

    var sB06 = [
        Star_B06[0][y1Pos],
        Star_B06[1][y1Pos],
        Star_B06[2][y2Pos % 4][hPos],
        Star_B06[3][y2Pos % 4][hPos],
        Star_B06[4][hPos],
        Star_B06[5][hPos]
    ];

    var OS05 = getStarArr(Star_OS5, 5, y2Pos);

    var Place12 = new Array(12);

    for (var i = 0; i < 12; i++) {
        var StarA = [], StarB = [], StarC = [], Star6 = [];
        var lenStar = [0, 0, 0, 0];

        for (var k = 0; k < 6; k++) {
            if (sZ06[k] === i) {
                StarA[lenStar[0]] = StarM_A14[k] + getS04Str(StarM_A14[k], sS04);
                lenStar[0] += 1;
            }
            if (sB06[k] === i) {
                StarB[lenStar[1]] = StarM_B06[k];
                lenStar[1] += 1;
            }
        }

        for (var k = 0; k < 8; k++) {
            if (sT08[k] === i) {
                StarA[lenStar[0]] = StarM_A14[k + 6] + getS04Str(StarM_A14[k + 6], sS04);
                lenStar[0] += 1;
            }
        }

        for (var k = 0; k < 7; k++) {
            if (sG07[k] === i) {
                Star6[lenStar[3]] = StarM_A07[k] + getS04Str(StarM_A07[k], sS04);
                lenStar[3] += 1;
            }
        }

        for (var k = 0; k < 5; k++) {
            if (OS05[k] === i) {
                StarC[lenStar[2]] = StarO_S05[k];
                lenStar[2] += 1;
            }
        }

        Place12[i] = {
            MangA: HeavenlyStems[((y1Pos % 5) * 2 + (i < 2 ? i + 2 : i) % 10) % 10] + EarthlyBranches[i],
            MangB: Palace[(12 - lPos + i) % 12],
            MangC: (bPos == i ? Palace[12] : ""),
            StarA: StarA,
            StarB: StarB,
            StarC: StarC,
            Star6: Star6
        };
    }

    return Place12;
}

function getStarArr(STAR, size, pos) {
    var starArray = [];
    for (var i = 0; i < size; i++) {
        starArray[i] = STAR[i][pos];
    }
    return starArray;
}

function getStarArrByPosArr(STAR, size, PosArr) {
    var starArray = [];
    for (var i = 0; i < size; i++) {
        starArray[i] = STAR[i][PosArr[i]];
    }
    return starArray;
}

function getS04Str(starName, sS04) {
    if (sS04[0] === starName) return '[祿]';
    if (sS04[1] === starName) return '[權]';
    if (sS04[2] === starName) return '[科]';
    if (sS04[3] === starName) return '[忌]';
    return '';
}

// =============================================================================
// 大限 / 流年計算函數
// =============================================================================

/**
 * 判斷大限順逆行方向
 * 傳統規則: 陽年男/陰年女 → 順行(+1), 陰年男/陽年女 → 逆行(-1)
 */
function getDaxianDirection(y1Pos, gender) {
    var isYangYear = (y1Pos % 2 === 0); // 甲0丙2戊4庚6壬8 = 陽
    var isMale = (gender === 'male');
    return ((isYangYear && isMale) || (!isYangYear && !isMale)) ? 1 : -1;
}

/**
 * 計算十二大限
 * @param {number} lifePalaceIndex - 命宮地支索引 (lPos)
 * @param {number} fiveEleIndex - 五行局索引 (fIndex)
 * @param {number} yearStemIndex - 年干索引 (y1Pos)
 * @param {string} gender - 'male' | 'female'
 * @param {Array} palaces - Place12 陣列
 */
function calculateMajorCycles(lifePalaceIndex, fiveEleIndex, yearStemIndex, gender, palaces) {
    var startAge = FiveEleStartAge[fiveEleIndex];
    var direction = getDaxianDirection(yearStemIndex, gender);
    var directionLabel = direction === 1 ? "順行" : "逆行";
    var cycles = [];

    for (var i = 0; i < 12; i++) {
        var cycleStartAge = startAge + (i * 10);
        var cycleEndAge = cycleStartAge + 9;
        var palaceIndex = ((lifePalaceIndex + (direction * i)) % 12 + 12) % 12;
        var palace = palaces[palaceIndex];

        var daxianStem = palace.MangA.substring(0, 1);
        var stemIndex = HeavenlyStems.indexOf(daxianStem);
        var s04 = getStarArr(Star_S04, 4, stemIndex);

        cycles.push({
            cycleNumber: i + 1,
            ageRange: cycleStartAge + "-" + cycleEndAge,
            startAge: cycleStartAge,
            endAge: cycleEndAge,
            palaceIndex: palaceIndex,
            palace: EarthlyBranches[palaceIndex],
            palaceName: palace.MangB.replace(/【|】/g, ''),
            stemBranch: palace.MangA,
            direction: directionLabel,
            fourTransformations: { L: s04[0], Q: s04[1], K: s04[2], J: s04[3] },
            stars: { StarA: palace.StarA, StarB: palace.StarB, StarC: palace.StarC, Star6: palace.Star6 }
        });
    }

    return {
        startAge: startAge,
        direction: directionLabel,
        fiveElementBureau: FiveElements[fiveEleIndex],
        cycles: cycles
    };
}

/**
 * 計算指定年份的流年資訊
 * @param {number} targetYear - 目標西元年
 * @param {Object} majorCyclesData - 大限資料 (calculateMajorCycles 的回傳值)
 * @param {Array} palaces - Place12 陣列
 * @param {number} birthYear - 出生農曆年 (用於計算虛歲)
 */
function calculateAnnualFortune(targetYear, majorCyclesData, palaces, birthYear) {
    var stemIndex = (targetYear - 4) % 10;
    var branchIndex = (targetYear - 4) % 12;
    var yearStemBranch = HeavenlyStems[stemIndex] + EarthlyBranches[branchIndex];

    // 流年命宮 = 該年地支所在宮位
    var fortunePalace = palaces[branchIndex];
    var s04 = getStarArr(Star_S04, 4, stemIndex);

    // 虛歲: 出生即算 1 歲
    var age = targetYear - birthYear + 1;

    // 查找當前所在大限
    var currentMajorCycle = null;
    for (var i = 0; i < majorCyclesData.cycles.length; i++) {
        var cycle = majorCyclesData.cycles[i];
        if (age >= cycle.startAge && age <= cycle.endAge) {
            currentMajorCycle = {
                cycleNumber: cycle.cycleNumber,
                ageRange: cycle.ageRange,
                palaceName: cycle.palaceName,
                stemBranch: cycle.stemBranch
            };
            break;
        }
    }

    return {
        year: targetYear,
        age: age,
        ageConvention: "虛歲",
        yearStemBranch: yearStemBranch,
        fortunePalaceIndex: branchIndex,
        fortunePalace: EarthlyBranches[branchIndex],
        fortunePalaceName: fortunePalace.MangB.replace(/【|】/g, ''),
        fourTransformations: { L: s04[0], Q: s04[1], K: s04[2], J: s04[3] },
        stars: { StarA: fortunePalace.StarA, StarB: fortunePalace.StarB, StarC: fortunePalace.StarC, Star6: fortunePalace.Star6 },
        currentMajorCycle: currentMajorCycle
    };
}

// =============================================================================
// 主要計算函數 - 封裝為標準接口
// =============================================================================

function calculateZiWeiChartComplete(birthData) {
    try {
        // 晚子時換日：以原始小時數判斷；只給地支「子」時無法區分，視為早子
        var chartDate = birthDateForDayDivide(birthData.year, birthData.month, birthData.day, birthData.originalHour);
        var y_Solar = chartDate.year;
        var m_Solar = chartDate.month;
        var d_Solar = chartDate.day;
        var h_Solar = birthData.hour;
        var g_Solar = birthData.gender;

        var state = computeZiWeiState(y_Solar, m_Solar, d_Solar, h_Solar, g_Solar, {
            lunarMode: birthData.lunarMode
        });
        var Place12 = state.palaces;

        var lunarYear = state.y;
        var lunarMonth = state.lunar.m;
        var lunarDay = state.lunar.d;
        var isLeapMonth = state.lunar.l;

        // 大限計算
        var majorCyclesData = calculateMajorCycles(state.lPos, state.fIndex, state.y1Pos, birthData.gender, Place12);

        // 流年計算 (僅在指定 targetYear 時)
        var annualFortune = null;
        if (birthData.targetYear) {
            annualFortune = calculateAnnualFortune(
                birthData.targetYear, majorCyclesData, Place12, state.lunar.y
            );
        }

        var result = {
            basicInfo: {
                solarDate: `${birthData.year}年${birthData.month}月${birthData.day}日`,
                lunarDate: `${lunarYear}年${isLeapMonth ? '閏' : ''}${lunarMonth}月${lunarDay}日 ${birthData.hour}時`,
                gender: birthData.gender === 'male' ? '男' : '女',
                location: birthData.location || '',
                lifePalace: Place12[state.lPos].MangA,
                bodyPalace: Place12[state.bPos].MangA,
                elementalBureau: state.f
            },
            calculationSource: {
                engine: "cubshuang/ZiWeiDouShu",
                version: "v5",
                implementationVersion: "2.9.0",
                repository: "https://github.com/cubshuang/ZiWeiDouShu",
                demoPage: "https://cubshuang.github.io/ZiWeiDouShu/",
                license: "MIT License"
            },
            palaceConfiguration: Place12,
            fourTransformations: {
                L: getStarArr(Star_S04, 4, state.y1Pos)[0],
                Q: getStarArr(Star_S04, 4, state.y1Pos)[1],
                K: getStarArr(Star_S04, 4, state.y1Pos)[2],
                J: getStarArr(Star_S04, 4, state.y1Pos)[3]
            },
            majorCycles: majorCyclesData,
            calculationStatus: 'SUCCESS'
        };

        if (annualFortune) {
            result.annualFortune = annualFortune;
        }

        return result;

    } catch (error) {
        return {
            calculationStatus: 'ERROR',
            errorMessage: error.message,
            calculationSource: {
                engine: "cubshuang/ZiWeiDouShu",
                version: "v5"
            }
        };
    }
}

// 模組導出
module.exports = {
    calculateZiWeiChartComplete,
    computeZiWei,
    // 以下供單元測試個別驗證各計算步驟
    computeZiWeiState,
    setZiwei,
    stepSetStar,
    getDaxianDirection,
    calculateMajorCycles,
    calculateAnnualFortune,
    HeavenlyStems,
    EarthlyBranches,
    Palace,
    FiveElements,
    FiveEleStartAge,
    StarM_A14,
    StarM_A07,
    StarM_B06,
    StarO_S05,
    Star_S04
};
