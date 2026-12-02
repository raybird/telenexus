# Yuan Tiangang Bazi Weight Module

## Scope

This module provides deterministic weight calculation for Yuan Tiangang style bazi-weight analysis.

- Runtime entry: `bmad-astrology-expert/scripts/generate_bazi_weight.js`
- Engine: `bmad-astrology-expert/scripts/bazi-weight-engine.js`
- Data constants: `bmad-astrology-expert/scripts/bazi-weight-data.js`
- Shared calendar utility: `bmad-astrology-expert/scripts/lunar-conversion.js`

## Deterministic contract

- Same input under same script/data version must produce the same output JSON.
- If script execution fails, stop and report the error.
- Do not infer missing values from prose rules.
- Year stem-branch and year weight use the converted lunar year, including the lunar-new-year boundary.
- Births from 23:00 count as the next day's 子時 (same convention as the chart engine); birth time is used as given, with no true-solar-time or daylight-saving correction.
- Leap months split at day 15 like the chart engine: days 1-15 use the month's own weight, day 16 onward uses the next month's weight.

## Input parameters

- `--year` required, integer
- Supported Gregorian birth dates: `1900-01-31` through `2049-12-31` (a birth at 23:00 or later on 2049-12-31 is rejected because the next day is out of range)
- `--month` required, `1-12`
- `--day` required, valid Gregorian day for month/year
- `--hour` required, `0-23`
- `--minute` optional, `0-59`, default `0`
- `--gender` required, `male|female` (no default; the script exits with an error when it is missing)
- `--location` optional; echoed in `basicInfo.location` only and not used in the calculation
- `--interpretation-mode` optional, `tier|song|detail|both`, default `both`

## Verse source (Taiwan version)

- Active source: `https://8558.tw/html/2011/07/news_ggu.html`
- Source type: Taiwan single-set verse text (not split male/female in this page)
- Import policy: store source text as-is for deterministic output

## Detail source (Taiwan version)

- Detail index source: `https://www.com1.tw/gu/chapter2`
- Per-weight detail pages: `https://www.com1.tw/gu/chapter2/<1..52>`
- Stored data: summary fields for male/female (`命格`, `格局`, `福氣指數`, `壽元`, `財運`, `適婚年齡`, `歌訣`, `解析摘要`)
- Local dataset: `bmad-astrology-expert/assets/data/bazi-weight-detail-com1.json`

## Usage

```bash
node bmad-astrology-expert/scripts/generate_bazi_weight.js --year 1990 --month 5 --day 15 --hour 14 --minute 30 --gender male
```

## Output summary

- `basicInfo`: solar/lunar display, year8Char, shichen
- `weightBreakdown`: year/month/day/hour/total weights
- `interpretation`: tier/message and/or source verse and/or detail summary (depends on `--interpretation-mode`)
- `calculationStatus`: `SUCCESS` or `ERROR`

## Validation checks

Run same input twice and compare output:

```bash
node bmad-astrology-expert/scripts/generate_bazi_weight.js --year 1990 --month 5 --day 15 --hour 14 --minute 30 --gender male > /tmp/w1.json
node bmad-astrology-expert/scripts/generate_bazi_weight.js --year 1990 --month 5 --day 15 --hour 14 --minute 30 --gender male > /tmp/w2.json
diff -u /tmp/w1.json /tmp/w2.json
```
