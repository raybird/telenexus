#!/usr/bin/env node

const { calculateBaziWeight } = require('./bazi-weight-engine.js');

function printUsage() {
  console.error('Usage: node generate_bazi_weight.js --year YYYY --month MM --day DD --hour HH [--minute MM] --gender male|female [--location PLACE] [--interpretation-mode tier|song|detail|both]');
  console.error('Example: node generate_bazi_weight.js --year 1990 --month 5 --day 15 --hour 14 --minute 30 --gender male --location Tainan --interpretation-mode both');
  console.error('  --location is echoed in basicInfo.location only; it is not used in the calculation (no longitude, time zone, true solar time or daylight saving correction)');
  console.error('Note: supported birth date range is 1900-01-31 through 2049-12-31.');
}

function fail(message) {
  console.error(`Error: ${message}`);
  printUsage();
  process.exit(1);
}

function parseArgs() {
  const args = process.argv.slice(2);
  const params = {};
  const allowed = new Set(['year', 'month', 'day', 'hour', 'minute', 'gender', 'location', 'interpretation-mode', 'help']);

  for (let i = 0; i < args.length; i += 1) {
    const token = args[i];
    if (!token.startsWith('--')) fail(`Invalid token format: ${token}`);
    const key = token.slice(2);
    if (!allowed.has(key)) fail(`Unknown argument: --${key}`);

    if (key === 'help') {
      params.help = true;
      continue;
    }

    const value = args[i + 1];
    if (value === undefined || value.startsWith('--')) fail(`Argument --${key} requires a value`);
    params[key] = value;
    i += 1;
  }

  return params;
}

function parseIntParam(name, value, min, max) {
  const v = String(value || '').trim();
  if (!/^\d+$/.test(v)) {
    throw new Error(`${name} must be an integer`);
  }
  const n = parseInt(v, 10);
  if (n < min || n > max) {
    throw new Error(`${name} out of range (${min}-${max})`);
  }
  return n;
}

function validateDate(year, month, day) {
  const d = new Date(year, month - 1, day);
  if (d.getFullYear() !== year || d.getMonth() !== month - 1 || d.getDate() !== day) {
    throw new Error(`Invalid date: ${year}-${month}-${day}`);
  }
}

function main() {
  try {
    const params = parseArgs();
    if (params.help) {
      printUsage();
      process.exit(0);
    }
    if (!params.year || !params.month || !params.day || !params.hour) {
      fail('Missing required arguments: year/month/day/hour');
    }

    const year = parseIntParam('year', params.year, 1900, 2049);
    const month = parseIntParam('month', params.month, 1, 12);
    const day = parseIntParam('day', params.day, 1, 31);
    const hour = parseIntParam('hour', params.hour, 0, 23);
    const minute = params.minute === undefined ? 0 : parseIntParam('minute', params.minute, 0, 59);
    validateDate(year, month, day);

    // 性別不預設：未提供時明確報錯，避免靜默推估
    const gender = params.gender;
    if (!['male', 'female'].includes(gender)) {
      throw new Error('gender is required and must be male or female');
    }

    const interpretationMode = params['interpretation-mode'] || 'both';
    if (!['tier', 'song', 'detail', 'both'].includes(interpretationMode)) {
      throw new Error('interpretation-mode must be tier, song, detail, or both');
    }

    const result = calculateBaziWeight({
      year,
      month,
      day,
      hour,
      minute,
      gender,
      location: params.location || '',
      interpretationMode
    });

    console.log(JSON.stringify(result, null, 2));

    if (!result || result.calculationStatus !== 'SUCCESS') {
      process.exit(1);
    }
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}

main();
