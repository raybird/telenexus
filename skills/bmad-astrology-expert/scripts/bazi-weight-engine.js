const {
  YEAR_WEIGHTS_BY_CYCLE_INDEX,
  MONTH_WEIGHTS,
  DAY_WEIGHTS,
  HOUR_WEIGHTS,
  TIER_RULES,
  SONG_VERSES_TW8558,
  SONG_SOURCE_TW8558,
  BAZI_WEIGHT_DETAIL_COM1
} = require('./bazi-weight-data.js');
const { solarToLunar, validateGregorianDate, birthDateForDayDivide } = require('./lunar-conversion.js');

const GAN = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸'];
const ZHI = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥'];

function cycleIndexFromGanZhiIndex(ganIndex, zhiIndex) {
  for (let i = 0; i < 60; i += 1) {
    if ((i % 10) === ganIndex && (i % 12) === zhiIndex) return i;
  }
  throw new Error('Unable to resolve cycle index from gan/zhi indexes');
}

function ganZhiYearBySolarYear(year) {
  const ganIndex = (year - 4) % 10;
  const zhiIndex = (year - 4) % 12;
  return {
    ganIndex,
    zhiIndex,
    year8Char: `${GAN[ganIndex]}${ZHI[zhiIndex]}`
  };
}

function hourToShichenIndex(hour) {
  if (!Number.isInteger(hour) || hour < 0 || hour > 23) {
    throw new Error('Hour must be an integer in 0-23');
  }
  if (hour === 0 || hour === 23) return 0;
  if (hour === 1 || hour === 2) return 1;
  if (hour % 2 === 0) return hour / 2;
  return (hour + 1) / 2;
}

function shichenLabel(index) {
  return ZHI[index];
}

function formatTotalWeight(total) {
  const liang = Math.floor(total / 10);
  const qian = total % 10;
  return `${liang}两${qian}钱`;
}

function resolveTier(totalWeight) {
  for (const rule of TIER_RULES) {
    if (totalWeight >= rule.min && totalWeight <= rule.max) {
      return {
        tier: rule.tier,
        message: rule.message
      };
    }
  }
  return {
    tier: 'unknown',
    message: 'No tier rule matched this total weight.'
  };
}

function resolveSong(totalWeight, gender) {
  const row = SONG_VERSES_TW8558[totalWeight];
  if (!row) {
    return {
      available: false,
      variant: gender || 'male',
      message: 'No verse found for this total weight in selected source.'
    };
  }
  return {
    available: true,
    source: SONG_SOURCE_TW8558,
    variant: gender || 'male',
    weightLabelZh: row.labelZh,
    verse: row.verse,
    note: 'Current Taiwan source is single-set verse text; male/female variants are not split in this source.'
  };
}

function resolveDetail(totalWeight, gender) {
  const container = BAZI_WEIGHT_DETAIL_COM1 && BAZI_WEIGHT_DETAIL_COM1.details_by_weight;
  const row = container ? container[String(totalWeight)] : null;
  const variant = (gender || 'male') === 'female' ? 'female' : 'male';

  if (!row) {
    return {
      available: false,
      variant,
      message: 'No detailed record found for this total weight in selected source.'
    };
  }

  return {
    available: true,
    variant,
    source: BAZI_WEIGHT_DETAIL_COM1.source,
    weightLabelZh: row.label_zh,
    detailUrl: row.detail_url,
    detail: row[variant] || {}
  };
}

function buildInterpretation(mode, tier, song, detail) {
  const m = mode || 'both';
  if (m === 'tier') {
    return {
      mode: 'tier',
      tier: tier.tier,
      message: tier.message,
      note: 'Tier interpretation only.'
    };
  }
  if (m === 'song') {
    return {
      mode: 'song',
      song
    };
  }
  if (m === 'detail') {
    return {
      mode: 'detail',
      detail
    };
  }
  return {
    mode: 'both',
    tier: tier.tier,
    message: tier.message,
    song,
    detail,
    note: 'Includes generic tier guidance, Taiwan source verse text, and summary detail records.'
  };
}

function calculateBaziWeight(birthData) {
  try {
    const year = birthData.year;
    const month = birthData.month;
    const day = birthData.day;
    const hour = birthData.hour;
    const minute = birthData.minute || 0;

    validateGregorianDate(year, month, day);
    if (!['male', 'female'].includes(birthData.gender)) {
      throw new Error('gender is required and must be male or female');
    }
    if (!Number.isInteger(minute) || minute < 0 || minute > 59) {
      throw new Error('Minute must be an integer in 0-59');
    }

    const lunarBase = birthDateForDayDivide(year, month, day, hour);
    const lunar = solarToLunar(lunarBase.year, lunarBase.month, lunarBase.day);
    const ganzhi = ganZhiYearBySolarYear(lunar.lunarYear);
    const cycleIndex = cycleIndexFromGanZhiIndex(ganzhi.ganIndex, ganzhi.zhiIndex);
    const shichenIndex = hourToShichenIndex(hour);

    const yearWeight = YEAR_WEIGHTS_BY_CYCLE_INDEX[cycleIndex];
    // 閏月以 15 日為界：16 日起按下個月計月重（與排盤一致）
    const weightMonth = lunar.isLeapMonth && lunar.lunarDay > 15 ? (lunar.lunarMonth % 12) + 1 : lunar.lunarMonth;
    const monthWeight = MONTH_WEIGHTS[weightMonth - 1];
    const dayWeight = DAY_WEIGHTS[lunar.lunarDay - 1];
    const hourWeight = HOUR_WEIGHTS[shichenIndex];
    const totalWeight = yearWeight + monthWeight + dayWeight + hourWeight;
    const tier = resolveTier(totalWeight);
    const song = resolveSong(totalWeight, birthData.gender);
    const detail = resolveDetail(totalWeight, birthData.gender);
    const interpretationMode = birthData.interpretationMode || 'both';
    if (!['tier', 'song', 'detail', 'both'].includes(interpretationMode)) {
      throw new Error('interpretationMode must be one of: tier, song, detail, both');
    }

    return {
      basicInfo: {
        solarDate: `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')} ${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`,
        lunarDate: `${lunar.lunarYear}年${lunar.isLeapMonth ? '閏' : ''}${lunar.lunarMonth}月${lunar.lunarDay}日`,
        year8Char: ganzhi.year8Char,
        shichen: shichenLabel(shichenIndex),
        gender: birthData.gender,
        location: birthData.location || ''
      },
      weightBreakdown: {
        yearWeight,
        monthWeight,
        dayWeight,
        hourWeight,
        totalWeight,
        totalWeightLabel: formatTotalWeight(totalWeight)
      },
      interpretation: buildInterpretation(interpretationMode, tier, song, detail),
      calculationSource: {
        engine: 'yuan-tiangang-bazi-weight',
        implementationVersion: '1.1.0',
        calendarConversion: 'embedded lunar conversion table (1900-01-31 to 2049-12-31)',
        sourceAttribution: 'Weight tables derived from published common data mapping',
        songSource: SONG_SOURCE_TW8558
      },
      calculationStatus: 'SUCCESS'
    };
  } catch (error) {
    return {
      calculationStatus: 'ERROR',
      errorMessage: error.message,
      calculationSource: {
        engine: 'yuan-tiangang-bazi-weight',
        implementationVersion: '1.0.0'
      }
    };
  }
}

module.exports = {
  calculateBaziWeight,
  solarToLunar,
  hourToShichenIndex,
  formatTotalWeight
};
