#!/usr/bin/env node
// 從 git 歷史產生每個內建技能歷來版本的 manifest（issue 0032）。
// sync-skills.mjs 用它認出部署 workspace 裡「沒改過的舊副本」：完全相同就退役，換成指向 /app/skills 的 symlink。
// 只讀已提交的內容；改了 skills/ 底下的技能（含新增、刪除），提交後重跑本腳本並提交產物。
//
// 用法：node scripts/build-skill-manifests.mjs [--check]
//   --check：不寫檔，產物與現有檔案不同時 exit 1
import { execFileSync } from 'child_process';
import { createHash } from 'crypto';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const outDir = path.join(repo, 'scripts', 'builtin-skill-manifests');
const check = process.argv.includes('--check');

function git(args, options = {}) {
  return execFileSync('git', args, { cwd: repo, maxBuffer: 256 * 1024 * 1024, ...options });
}

function skillNames() {
  const out = git(['log', '--format=', '--name-only', '--', 'skills/']).toString();
  const names = new Set();
  for (const line of out.split('\n')) {
    const match = line.match(/^skills\/([^/]+)\//);
    if (match) names.add(match[1]);
  }
  return [...names].sort();
}

/** 指定提交裡 skills/{name} 的 manifest；目錄不存在時回傳 null，含 symlink 或子模組時拋錯。 */
function manifestAt(name, commit) {
  const prefix = `skills/${name}/`;
  const out = git(['ls-tree', '-r', '-t', '-z', commit, '--', prefix]).toString();
  const files = {};
  const directories = [];
  for (const entry of out.split('\0').filter(Boolean)) {
    const [meta, entryPath] = entry.split('\t');
    const [mode, type, object] = meta.split(' ');
    if (!entryPath.startsWith(prefix)) continue;
    const relative = entryPath.slice(prefix.length);
    if (type === 'tree') {
      directories.push(relative);
    } else if (type === 'blob' && mode !== '120000') {
      files[relative] = createHash('sha256').update(git(['cat-file', 'blob', object])).digest('hex');
    } else {
      throw new Error(`${commit}:${entryPath} 是 symlink 或子模組，無法產生 manifest`);
    }
  }
  if (Object.keys(files).length === 0) return null;
  directories.sort();
  return { directories, files: Object.fromEntries(Object.entries(files).sort(([a], [b]) => a.localeCompare(b))) };
}

function contentKey(manifest) {
  return JSON.stringify([manifest.directories, manifest.files]);
}

const outputs = new Map();
for (const name of skillNames()) {
  // 由舊到新；同一份內容只留最早出現的版本。
  const commits = git(['log', '--reverse', '--format=%H', '--', `skills/${name}/`])
    .toString()
    .split('\n')
    .filter(Boolean);
  const versions = [];
  const seen = new Set();
  for (const commit of commits) {
    const manifest = manifestAt(name, commit);
    if (!manifest) continue; // 該提交刪除了這個技能
    const key = contentKey(manifest);
    if (seen.has(key)) continue;
    seen.add(key);
    versions.push({ id: commit.slice(0, 7), sourceCommit: commit, ...manifest });
  }
  // HEAD 的 skills/ 已經沒有它：sync-skills 不為它建 link，即使部署的 skills/ 還留著舊目錄。
  const retired = git(['ls-tree', 'HEAD', '--', `skills/${name}`]).toString().trim() === '';
  outputs.set(`${name}.json`, `${JSON.stringify({ name, retired, versions }, null, 2)}\n`);
}

const existing = fs.existsSync(outDir) ? fs.readdirSync(outDir).filter((file) => file.endsWith('.json')) : [];
const stale = existing.filter((file) => !outputs.has(file));
const changed = [...outputs].filter(([file, content]) => {
  const target = path.join(outDir, file);
  return !fs.existsSync(target) || fs.readFileSync(target, 'utf8') !== content;
});

if (check) {
  if (changed.length || stale.length) {
    for (const [file] of changed) console.error(`需要更新：scripts/builtin-skill-manifests/${file}`);
    for (const file of stale) console.error(`多餘的檔案：scripts/builtin-skill-manifests/${file}`);
    process.exit(1);
  }
  console.log(`內建技能 manifest 與 git 歷史一致（${outputs.size} 個技能）`);
} else {
  fs.mkdirSync(outDir, { recursive: true });
  for (const [file, content] of changed) fs.writeFileSync(path.join(outDir, file), content);
  for (const file of stale) fs.rmSync(path.join(outDir, file));
  for (const [file, content] of outputs) {
    const { versions } = JSON.parse(content);
    console.log(`${file}: ${versions.map((version) => version.id).join(', ')}`);
  }
}
