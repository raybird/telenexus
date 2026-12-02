const YEAR_INFO = [
  0x04bd8, 0x04ae0, 0x0a570, 0x054d5, 0x0d260, 0x0d950, 0x16554, 0x056a0, 0x09ad0, 0x055d2,
  0x04ae0, 0x0a5b6, 0x0a4d0, 0x0d250, 0x1d255, 0x0b540, 0x0d6a0, 0x0ada2, 0x095b0, 0x14977,
  0x04970, 0x0a4b0, 0x0b4b5, 0x06a50, 0x06d40, 0x1ab54, 0x02b60, 0x09570, 0x052f2, 0x04970,
  0x06566, 0x0d4a0, 0x0ea50, 0x16a95, 0x05ad0, 0x02b60, 0x186e3, 0x092e0, 0x1c8d7, 0x0c950,
  0x0d4a0, 0x1d8a6, 0x0b550, 0x056a0, 0x1a5b4, 0x025d0, 0x092d0, 0x0d2b2, 0x0a950, 0x0b557,
  0x06ca0, 0x0b550, 0x15355, 0x04da0, 0x0a5b0, 0x14573, 0x052b0, 0x0a9a8, 0x0e950, 0x06aa0,
  0x0aea6, 0x0ab50, 0x04b60, 0x0aae4, 0x0a570, 0x05260, 0x0f263, 0x0d950, 0x05b57, 0x056a0,
  0x096d0, 0x04dd5, 0x04ad0, 0x0a4d0, 0x0d4d4, 0x0d250, 0x0d558, 0x0b540, 0x0b6a0, 0x195a6,
  0x095b0, 0x049b0, 0x0a974, 0x0a4b0, 0x0b27a, 0x06a50, 0x06d40, 0x0af46, 0x0ab60, 0x09570,
  0x04af5, 0x04970, 0x064b0, 0x074a3, 0x0ea50, 0x06b58, 0x05ac0, 0x0ab60, 0x096d5, 0x092e0,
  0x0c960, 0x0d954, 0x0d4a0, 0x0da50, 0x07552, 0x056a0, 0x0abb7, 0x025d0, 0x092d0, 0x0cab5,
  0x0a950, 0x0b4a0, 0x0baa4, 0x0ad50, 0x055d9, 0x04ba0, 0x0a5b0, 0x15176, 0x052b0, 0x0a930,
  0x07954, 0x06aa0, 0x0ad50, 0x05b52, 0x04b60, 0x0a6e6, 0x0a4e0, 0x0d260, 0x0ea65, 0x0d530,
  0x05aa0, 0x076a3, 0x096d0, 0x04afb, 0x04ad0, 0x0a4d0, 0x1d0b6, 0x0d250, 0x0d520, 0x0dd45,
  0x0b5a0, 0x056d0, 0x055b2, 0x049b0, 0x0a577, 0x0a4b0, 0x0aa50, 0x1b255, 0x06d20, 0x0ada0
];

const MIN_YEAR = 1900;
const MAX_YEAR = 2049;
const MIN_SOLAR_MONTH = 1;
const MIN_SOLAR_DAY = 31;

function isLeapYear(year) {
  return (year % 4 === 0 && year % 100 !== 0) || (year % 400 === 0);
}

function daysInSolarMonth(year, month) {
  const arr = [31, (isLeapYear(year) ? 29 : 28), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return arr[month - 1];
}

function validateGregorianDate(year, month, day) {
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    throw new Error('Year/month/day must be integers');
  }
  if (year < MIN_YEAR || year > MAX_YEAR) {
    throw new Error(`Supported year range is ${MIN_YEAR}-${MAX_YEAR}`);
  }
  if (month < 1 || month > 12) {
    throw new Error('Month out of range (1-12)');
  }
  if (day < 1 || day > daysInSolarMonth(year, month)) {
    throw new Error('Day out of range for month/year');
  }
  if (year === MIN_YEAR && month === MIN_SOLAR_MONTH && day < MIN_SOLAR_DAY) {
    throw new Error('Supported Gregorian date range starts at 1900-01-31');
  }
}

function leapMonth(year) {
  return YEAR_INFO[year - MIN_YEAR] & 0x0f;
}

function leapDays(year) {
  const lm = leapMonth(year);
  if (lm === 0) return 0;
  return (YEAR_INFO[year - MIN_YEAR] & 0x10000) ? 30 : 29;
}

function monthDays(year, month) {
  return (YEAR_INFO[year - MIN_YEAR] & (0x10000 >> month)) ? 30 : 29;
}

function lunarYearDays(year) {
  const code = YEAR_INFO[year - MIN_YEAR];
  let sum = 348;
  let mask = 0x8000;
  for (let i = 0; i < 12; i += 1) {
    if (code & mask) sum += 1;
    mask >>= 1;
  }
  return sum + leapDays(year);
}

function solarToLunar(year, month, day) {
  validateGregorianDate(year, month, day);

  const base = Date.UTC(MIN_YEAR, MIN_SOLAR_MONTH - 1, MIN_SOLAR_DAY);
  const current = Date.UTC(year, month - 1, day);
  let offset = Math.floor((current - base) / 86400000);

  let lunarYear = MIN_YEAR;
  let days = lunarYearDays(lunarYear);
  while (offset >= days) {
    offset -= days;
    lunarYear += 1;
    if (lunarYear > MAX_YEAR) {
      throw new Error('Lunar conversion overflow: year out of supported range');
    }
    days = lunarYearDays(lunarYear);
  }

  const lm = leapMonth(lunarYear);
  let isLeap = false;
  let lunarMonth = 1;

  while (true) {
    const md = isLeap ? leapDays(lunarYear) : monthDays(lunarYear, lunarMonth);
    if (offset < md) break;
    offset -= md;

    if (lm > 0 && lunarMonth === lm && !isLeap) {
      isLeap = true;
    } else {
      if (isLeap) isLeap = false;
      lunarMonth += 1;
    }
  }

  return {
    lunarYear,
    lunarMonth,
    lunarDay: offset + 1,
    isLeapMonth: isLeap
  };
}

// 晚子時（23:00 起）換日：排盤與稱骨一律以隔日換算農曆，與 iztro dayDivide 'forward' 一致
function birthDateForDayDivide(year, month, day, hour) {
  if (hour !== 23) return { year, month, day };
  const next = new Date(Date.UTC(year, month - 1, day + 1));
  const shifted = { year: next.getUTCFullYear(), month: next.getUTCMonth() + 1, day: next.getUTCDate() };
  if (shifted.year > MAX_YEAR) {
    throw new Error(`晚子時換日後為 ${shifted.year}-${String(shifted.month).padStart(2, '0')}-${String(shifted.day).padStart(2, '0')}，超出支援範圍（至 ${MAX_YEAR}-12-31）`);
  }
  return shifted;
}

module.exports = {
  MIN_YEAR,
  MAX_YEAR,
  isLeapYear,
  daysInSolarMonth,
  validateGregorianDate,
  solarToLunar,
  birthDateForDayDivide
};
