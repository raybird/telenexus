import fs from 'fs';
import path from 'path';
import { createHash } from 'crypto';
import { fileURLToPath } from 'url';

// 2026-12-02（issue 0032）：內建技能不再複製到 workspace，改在專案層放指向 BUILTIN_SKILLS_DIR 的 symlink，
// 內建技能永遠等於映像／bundle 的版本。既有部署裡「與某個已出貨版本完全相同」的副本移到 retired-skills/，
// 客製過的保留並警告。已出貨版本由 scripts/build-skill-manifests.mjs 從 git 歷史產生。
const sourceDir = path.resolve(process.env.BUILTIN_SKILLS_DIR || '/app/skills');
const manifestsDir = process.env.BUILTIN_SKILL_MANIFESTS_DIR
  ? path.resolve(process.env.BUILTIN_SKILL_MANIFESTS_DIR)
  : fileURLToPath(new URL('./builtin-skill-manifests/', import.meta.url));
// 支援多個目標：OPENCODE_SKILLS_DIRS (逗號分隔) 優先，否則回退到單一 OPENCODE_SKILLS_DIR，最後預設專案層級。
// 第一個目標視為「主要 (專案層)」：只在這裡建 link，並用來產生 AGENTS.md / skills-summary 索引；
// 其他目標（全域層）只退役舊副本。
const targetDirs = (
  process.env.OPENCODE_SKILLS_DIRS ||
  process.env.OPENCODE_SKILLS_DIR ||
  '/app/workspace/.opencode/skills'
)
  .split(',')
  .map((dir) => dir.trim())
  .filter(Boolean);
const primarySkillsDir = targetDirs[0];

// 已退役技能保留時的補充說明（沿用 issue 0010 的警告文字）。
const RETIRED_NOTES = { 'agent-browser': '舊瀏覽器後端不可用。' };

function ensureDir(dir) {
  fs.mkdirSync(dir, { recursive: true });
}

function isMissing(error) {
  return error.code === 'ENOENT';
}

function pathHasSymlink(candidate) {
  let current = path.resolve(candidate);
  while (true) {
    try {
      if (fs.lstatSync(current).isSymbolicLink()) return true;
    } catch (error) {
      if (!isMissing(error)) throw error;
    }
    const parent = path.dirname(current);
    if (parent === current) return false;
    current = parent;
  }
}

/** 目錄的檔案雜湊與子目錄清單；含 symlink 或其他特殊檔案時回傳 null。 */
function scanDirectory(candidate) {
  if (pathHasSymlink(candidate)) return null;
  const files = Object.create(null);
  const directories = [];
  function scan(dir, prefix = '') {
    if (!fs.lstatSync(dir).isDirectory()) return false;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const relative = prefix ? `${prefix}/${entry.name}` : entry.name;
      const item = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        directories.push(relative);
        if (!scan(item, relative)) return false;
      } else if (entry.isFile()) {
        files[relative] = createHash('sha256').update(fs.readFileSync(item)).digest('hex');
      } else return false;
    }
    return true;
  }
  if (!scan(candidate)) return null;
  return { files, directories };
}

/** scanDirectory 的結果是否與 manifest（files: 相對路徑→sha256、directories）完全相同。 */
function sameContent(scanned, manifest) {
  const expectedFiles = Object.keys(manifest.files).sort();
  return JSON.stringify(Object.keys(scanned.files).sort()) === JSON.stringify(expectedFiles) &&
    expectedFiles.every((name) => scanned.files[name] === manifest.files[name]) &&
    JSON.stringify([...scanned.directories].sort()) === JSON.stringify([...manifest.directories].sort());
}

function retiredSkillsDir(targetDir) {
  return path.join(path.dirname(targetDir), 'retired-skills');
}

/** 每個內建技能（含已退役）的已出貨版本：name → { retired, versions }。 */
function loadRegistry() {
  const registry = new Map();
  if (!fs.existsSync(manifestsDir)) return registry;
  for (const file of fs.readdirSync(manifestsDir).filter((name) => name.endsWith('.json')).sort()) {
    const manifest = JSON.parse(fs.readFileSync(path.join(manifestsDir, file), 'utf8'));
    registry.set(manifest.name, { retired: manifest.retired === true, versions: manifest.versions || [] });
  }
  return registry;
}

/** BUILTIN_SKILLS_DIR 底下含 SKILL.md 的目錄名稱。 */
function sourceSkillNames() {
  return fs.readdirSync(sourceDir, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && fs.existsSync(path.join(sourceDir, entry.name, 'SKILL.md')))
    .map((entry) => entry.name);
}

function readLinkTarget(candidate) {
  return path.resolve(path.dirname(candidate), fs.readlinkSync(candidate));
}

/**
 * 目標裡 {name} 的現況：
 * missing／builtin-link（指向 BUILTIN_SKILLS_DIR/{name}）／other-link／shipped（與某個已出貨版本或目前版本相同）／custom。
 */
function classify(candidate, name, entry, current) {
  let stat;
  try {
    stat = fs.lstatSync(candidate);
  } catch (error) {
    if (isMissing(error)) return { kind: 'missing' };
    throw error;
  }
  if (stat.isSymbolicLink()) {
    const target = readLinkTarget(candidate);
    return target === path.join(sourceDir, name) ? { kind: 'builtin-link' } : { kind: 'other-link', target };
  }
  let scanned;
  try {
    scanned = scanDirectory(candidate);
  } catch (error) {
    // 另一個服務在掃描途中把它搬走了。
    if (isMissing(error)) return { kind: 'missing' };
    throw error;
  }
  if (scanned) {
    const version = (entry?.versions || []).find((item) => sameContent(scanned, item));
    if (version) return { kind: 'shipped', id: version.id };
    if (current && sameContent(scanned, current)) return { kind: 'shipped', id: 'current' };
  }
  return { kind: 'custom' };
}

function createBuiltinLink(candidate, name) {
  const target = path.join(sourceDir, name);
  try {
    fs.symlinkSync(target, candidate, 'dir');
    return true;
  } catch (error) {
    // 另一個服務已建好同一個 link。
    if (error.code === 'EEXIST') return false;
    throw error;
  }
}

/**
 * 處理一個目標裡的一個技能。回傳 linked／retired／kept 或 null（沒有變動）。
 * telenexus 與 agent-runner 會同時執行本腳本：搬移或建 link 撞到另一個服務已完成的結果時安靜結束，
 * 警告前再看一次原處，另一個服務已處理就不警告（沿用 issue 0026 AC-1 的判斷）。
 */
function handleSkill(targetDir, name, entry, current, inSource, isPrimary) {
  const candidate = path.join(targetDir, name);
  const retired = entry?.retired === true;
  // 建 link 只看來源有沒有這個技能；current（目前版本的雜湊）只用來認出與目前版本相同的副本，
  // 來源掃描失敗（例如技能裡含 symlink）也照樣建 link（2026-12-02 審查 S3）。
  const linkable = isPrimary && inSource && !retired;
  const builtinPath = path.join(sourceDir, name);
  const backupPrefix = path.join(retiredSkillsDir(targetDir), `${name}-`);
  const settledElsewhere = () => {
    const state = classify(candidate, name, entry, current).kind;
    return state === 'missing' || (state === 'builtin-link' && linkable);
  };
  const keep = (message) => {
    if (settledElsewhere()) return null;
    console.warn(message);
    return 'kept';
  };
  const keepMessage = (detail) => {
    if (retired) return `[SkillSync] ${name} 無法自動遷移，已保留 ${candidate}；${detail}請人工確認自訂內容。${RETIRED_NOTES[name] || ''}`;
    if (isPrimary) return `[SkillSync] ${name} ${detail}已保留 ${candidate}，它取代了內建版本；請人工比對 ${builtinPath}。`;
    return `[SkillSync] ${name} ${detail}已保留 ${candidate}（專案層的內建版本優先）；請人工比對 ${builtinPath}。`;
  };

  const state = classify(candidate, name, entry, current);
  switch (state.kind) {
    case 'missing':
      if (linkable && createBuiltinLink(candidate, name)) {
        console.log(`[SkillSync] Linked builtin ${name} -> ${builtinPath}`);
        return 'linked';
      }
      return null;
    case 'builtin-link':
      // 已退役的名稱仍連到部署 skills/ 殘留的舊目錄：不動它，提醒維護者。
      return retired ? keep(keepMessage('是連到內建目錄的 symlink，')) : null;
    case 'other-link':
      return keep(keepMessage(`是指向 ${state.target} 的 symlink，`));
    case 'custom':
      return keep(keepMessage('有自訂內容，'));
    case 'shipped': {
      const backupPath = `${backupPrefix}${state.id}`;
      if (pathHasSymlink(retiredSkillsDir(targetDir))) return keep(keepMessage('的備份位置含 symlink，'));
      if (fs.existsSync(backupPath)) return keep(keepMessage(`備份 ${backupPath} 已存在，`));
      ensureDir(path.dirname(backupPath));
      try {
        fs.renameSync(candidate, backupPath);
      } catch (error) {
        // 另一個服務在檢查之後先完成了：原處已搬走（ENOENT）或已換成 link（改名到既有備份得到 EISDIR）。
        // 錯誤碼隨交錯與平台而不同，一律以原處的現況判斷（2026-12-02 審查 S1）。
        if (settledElsewhere()) return null;
        throw error;
      }
      console.log(`[SkillSync] Retired builtin ${name} copy: ${backupPath}`);
      if (linkable && createBuiltinLink(candidate, name)) console.log(`[SkillSync] Linked builtin ${name} -> ${builtinPath}`);
      return 'retired';
    }
    default:
      return null;
  }
}

/** 專案層裡指向 BUILTIN_SKILLS_DIR 內、目標已不存在的 link（內建技能被移除後留下的）刪除；其他斷 link 不動。 */
function removeDanglingBuiltinLinks(targetDir) {
  for (const entry of fs.readdirSync(targetDir, { withFileTypes: true })) {
    if (!entry.isSymbolicLink()) continue;
    const candidate = path.join(targetDir, entry.name);
    const target = readLinkTarget(candidate);
    const relative = path.relative(sourceDir, target);
    if (relative.startsWith('..') || path.isAbsolute(relative) || fs.existsSync(target)) continue;
    try {
      fs.unlinkSync(candidate);
      console.log(`[SkillSync] Removed dangling builtin link: ${candidate}`);
    } catch (error) {
      if (!isMissing(error)) throw error;
    }
  }
}

// 升級的暫存目錄只存在幾毫秒；行程在途中被殺才會留下。超過 1 小時的才清，避開另一個服務正在用的那份；
// 只認 .web-reading-new-* 目錄，retired-skills 路徑含 symlink 時不動（issue 0026 AC-3）。
// 2026-12-02 起不再產生這類暫存，清理留給舊版本留下的目錄。
const STALE_STAGING_MS = 60 * 60 * 1000;
const STAGING_PREFIX = '.web-reading-new-';

function purgeStaleWebReadingStaging(targetDir) {
  const dir = retiredSkillsDir(targetDir);
  if (!fs.existsSync(dir) || pathHasSymlink(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (!entry.isDirectory() || !entry.name.startsWith(STAGING_PREFIX) || entry.name.length === STAGING_PREFIX.length) continue;
    const staging = path.join(dir, entry.name);
    try {
      if (Date.now() - fs.lstatSync(staging).mtimeMs < STALE_STAGING_MS) continue;
      fs.rmSync(staging, { recursive: true, force: true });
      console.log(`[SkillSync] Removed stale web-reading staging: ${staging}`);
    } catch (error) {
      if (!isMissing(error)) throw error;
    }
  }
}

function syncBuiltinSkills() {
  targetDirs.forEach(ensureDir);
  targetDirs.forEach((targetDir) => {
    try {
      purgeStaleWebReadingStaging(targetDir);
    } catch (error) {
      console.warn(`[SkillSync] 清除過期的 web-reading 暫存失敗（${targetDir}）：${error instanceof Error ? error.message : String(error)}`);
    }
  });
  // 來源不在（例如掛載失敗）時不退役也不清 link：沒有內建版本可接，維持原狀等下次啟動。
  if (!fs.existsSync(sourceDir)) {
    console.log(`[SkillSync] Builtin skills source not found: ${sourceDir}`);
    return;
  }

  const registry = loadRegistry();
  const available = new Set(sourceSkillNames());
  const names = [...new Set([...registry.keys(), ...available])].sort();
  const counts = { linked: 0, retired: 0, kept: 0 };
  for (const name of names) {
    const entry = registry.get(name);
    const inSource = available.has(name);
    let current = null;
    // 以真實路徑掃描：來源路徑經過 symlink（開發機常見）不影響比對。
    if (inSource && entry?.retired !== true) {
      try {
        current = scanDirectory(fs.realpathSync(path.join(sourceDir, name)));
      } catch {
        // 讀不到目前版本只影響「與目前版本相同」的判斷，已登記的版本照常比對。
      }
    }
    for (const [index, targetDir] of targetDirs.entries()) {
      // 單一技能失敗只警告那個技能，其他照常處理（沿用 2026-11-12 審查 S1 的原則）。
      try {
        const result = handleSkill(targetDir, name, entry, current, inSource, index === 0);
        if (result) counts[result] += 1;
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        console.warn(`[SkillSync] ${name} 未處理，保留原本的版本（${targetDir}）：${message}`);
      }
    }
  }
  try {
    removeDanglingBuiltinLinks(primarySkillsDir);
  } catch (error) {
    console.warn(`[SkillSync] 清除失效的內建技能 link 失敗：${error instanceof Error ? error.message : String(error)}`);
  }

  console.log(
    `[SkillSync] Builtin skills: linked=${counts.linked}, retired=${counts.retired}, kept=${counts.kept}, source=${sourceDir}, targets=${targetDirs.join(', ')}`
  );
}

function extractFrontmatter(content) {
  const match = content.match(/^---\n([\s\S]*?)\n---/);
  if (!match) return {};
  const fm = {};
  for (const line of match[1].split('\n')) {
    const colonIdx = line.indexOf(':');
    if (colonIdx === -1) continue;
    const key = line.slice(0, colonIdx).trim();
    const value = line.slice(colonIdx + 1).trim().replace(/^["']|["']$/g, '');
    // 跳過 YAML 多行語法 (|, >, |-) 或空值
    if (key && value && value !== '|' && value !== '>' && value !== '|-') fm[key] = value;
  }
  return fm;
}

/** 專案層的技能（目錄或指向目錄的 symlink，斷 link 略過）：{ dirName, name, description }。 */
function listPrimarySkills() {
  const skills = [];
  for (const entry of fs.readdirSync(primarySkillsDir, { withFileTypes: true })) {
    if (!entry.isDirectory() && !entry.isSymbolicLink()) continue;
    const skillMdPath = path.join(primarySkillsDir, entry.name, 'SKILL.md');
    if (!fs.existsSync(skillMdPath)) continue;
    const fm = extractFrontmatter(fs.readFileSync(skillMdPath, 'utf-8'));
    skills.push({ dirName: entry.name, name: fm.name || entry.name, description: fm.description || '' });
  }
  return skills;
}

// 掃描 opencode skills 目錄，自動產生 .opencode/AGENTS.md
// 讓每個新 session 都能知道有哪些 skills 以及如何使用它們
function generateOpencodeAgentsMd() {
  const agentsMdPath = path.join(path.dirname(primarySkillsDir), 'AGENTS.md');

  if (!fs.existsSync(primarySkillsDir)) {
    console.log('[SkillSync] opencode skills dir not found, skipping AGENTS.md generation');
    return;
  }

  const skills = listPrimarySkills();
  if (skills.length === 0) {
    console.log('[SkillSync] No skills with SKILL.md found, skipping AGENTS.md generation');
    return;
  }

  const lines = [
    '<!-- 此文件由 sync-skills.mjs 自動生成，請勿手動編輯 -->',
    '# 可用技能索引 (Skills Index)',
    '',
    '**使用規則**：需要使用某項技能時，請先讀取對應的 SKILL.md 了解詳細操作說明，然後再執行。',
    '',
    '## 已安裝技能',
    '',
  ];

  for (const skill of skills) {
    lines.push(`### ${skill.name}`);
    if (skill.description) {
      lines.push(`- **描述**: ${skill.description}`);
    }
    lines.push(`- **說明文件**: \`.opencode/skills/${skill.dirName}/SKILL.md\``);
    lines.push('');
  }

  fs.writeFileSync(agentsMdPath, lines.join('\n'), 'utf-8');
  console.log(
    `[SkillSync] Generated .opencode/AGENTS.md with ${skills.length} skills: ${agentsMdPath}`
  );
}

function generateSkillsSummaryMd() {
  const projectDir = process.env.APP_PROJECT_DIR || process.cwd();
  const contextDir = path.join(projectDir, 'workspace', 'context');
  const summaryPath = path.join(contextDir, 'skills-summary.md');

  if (!fs.existsSync(primarySkillsDir)) {
    console.log('[SkillSync] opencode skills dir not found, skipping skills-summary.md generation');
    return;
  }

  const lines = listPrimarySkills().map((skill) => (skill.description ? `- ${skill.name}: ${skill.description}` : `- ${skill.name}`));
  if (lines.length === 0) {
    console.log('[SkillSync] No skills found, skipping skills-summary.md generation');
    return;
  }

  fs.mkdirSync(contextDir, { recursive: true });
  fs.writeFileSync(summaryPath, lines.join('\n') + '\n', 'utf-8');
  console.log(`[SkillSync] Generated skills-summary.md with ${lines.length} skills: ${summaryPath}`);
}

try {
  syncBuiltinSkills();
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  console.warn(`[SkillSync] Failed: ${message}`);
}

try {
  generateOpencodeAgentsMd();
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  console.warn(`[SkillSync] AGENTS.md generation failed: ${message}`);
}

try {
  generateSkillsSummaryMd();
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  console.warn(`[SkillSync] skills-summary.md generation failed: ${message}`);
}
