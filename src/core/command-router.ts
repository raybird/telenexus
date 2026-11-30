import type { BotCommandSpec, Connector, UnifiedMessage } from '../types/index.js';
import type { MemoryManager } from './memory.js';
import type { Scheduler } from './scheduler.js';
import fs from 'fs';
import path from 'path';
import yaml from 'js-yaml';
import { parseBool } from '../utils/env.js';
import { readAppVersion } from '../utils/app-version.js';
import { resolveProjectDir } from '../utils/paths.js';
import { applyModel, listModels, readModelState, resetModel } from './model-config.js';
import type { OpenResult } from '../services/panel-controller.js';

type CommandContext = {
  msg: UnifiedMessage;
  userId: string;
  content: string;
  connector: Connector;
  memory: MemoryManager;
  scheduler: Scheduler;
  requestNewSession: (userId: string) => void;
};

/** /panel 指令需要的面板控制介面（實作在 services/panel-controller.ts）。 */
export type PanelCommandTarget = {
  adminUserId: string;
  open(): Promise<OpenResult>;
  close(reason: 'manual'): Promise<{ wasOpen: boolean }>;
};

const TELEGRAM_BOT_COMMAND_RE = /^[a-z0-9_]{1,32}$/;

const PASSTHROUGH_COMMAND_DESCRIPTIONS = new Map([
  ['compress', '轉交給 CLI 壓縮目前對話'],
  ['compact', '轉交給 CLI 精簡目前對話'],
  ['clear', '轉交給 CLI 清除目前會話']
]);

type CommandDefinition = {
  name: string;
  match: (content: string) => boolean;
  execute: (context: CommandContext) => Promise<void>;
};

export class CommandRouter {
  private commands: CommandDefinition[] = [];
  private panel: PanelCommandTarget | null = null;
  private readonly maxSendFileBytes = 45 * 1024 * 1024;
  private readonly sendFileStrictTempOnly = parseBool(
    process.env.SEND_FILE_STRICT_TEMP_ONLY,
    false
  );
  private defaultPassthroughCommandWhitelist: Set<string> = new Set([
    '/compress',
    '/compact',
    '/clear'
  ]);

  constructor() {
    this.registerDefaultCommands();
  }

  /** 不能使用面板指令時回傳原因（沒有設定、不是私聊、不是管理員）。 */
  private panelDenied(msg: UnifiedMessage, userId: string): string | null {
    if (!this.panel) return 'ℹ️ 模型設定面板未啟用。';
    // 只接受 Telegram 私聊；Web Console 的訊息沒有 telegram 欄位，也不能開面板（review-87b6cf6 M1）
    if (msg.telegram?.chatType !== 'private') {
      return 'ℹ️ 模型設定面板只能在與 Bot 的私聊中使用。';
    }
    if (userId !== this.panel.adminUserId) return '❌ 只有管理員可以使用模型設定面板。';
    return null;
  }

  registerCommand(command: CommandDefinition): void {
    this.commands.push(command);
  }

  /** issue 0030：模型面板入口；沒有設定時 /panel 回覆未啟用。 */
  setPanel(panel: PanelCommandTarget | null): void {
    this.panel = panel;
  }

  /** 取得同步至 Telegram 指令選單（setMyCommands）的完整指令清單。 */
  getBotCommands(): BotCommandSpec[] {
    const commands: BotCommandSpec[] = [
      { command: 'start', description: '顯示指令說明與功能列表' },
      ...(this.panel !== null
        ? [
            { command: 'panel', description: '開啟模型設定面板（Mini App，私聊限定）' },
            { command: 'panel_close', description: '立即關閉模型設定面板入口' }
          ]
        : []),
      { command: 'model', description: '顯示目前使用的模型與來源' },
      { command: 'models', description: '列出可用模型（可接 provider 篩選）' },
      { command: 'set_model', description: '切換使用模型（/set_model [id]）' },
      { command: 'reset_model', description: '清除模型覆寫，恢復基礎設定' },
      { command: 'new', description: '下一則訊息改用全新 CLI 會話' },
      { command: 'reset', description: '清除 AI 短期對話記憶' },
      { command: 'abort', description: '中止目前執行中的任務並清空佇列' },
      { command: 'reflect', description: '手動觸發一次追蹤分析' },
      { command: 'send_file', description: '回傳專案內的檔案（/send_file 路徑）' },
      { command: 'list_schedules', description: '查看目前所有排程' },
      { command: 'add_schedule', description: '新增排程（名稱 | Cron | 提示詞）' },
      { command: 'remove_schedule', description: '刪除指定 ID 的排程' }
    ];

    const seen = new Set(commands.map((item) => item.command));
    for (const token of this.loadPassthroughCommandWhitelist()) {
      const command = token.slice(1);
      if (!TELEGRAM_BOT_COMMAND_RE.test(command) || seen.has(command)) {
        continue;
      }
      seen.add(command);
      commands.push({
        command,
        description: PASSTHROUGH_COMMAND_DESCRIPTIONS.get(command) ?? '轉交給底層 CLI 處理'
      });
    }

    return commands;
  }

  async handleMessage(
    msg: UnifiedMessage,
    deps: {
      connector: Connector;
      memory: MemoryManager;
      scheduler: Scheduler;
      requestNewSession: (userId: string) => void;
    }
  ): Promise<boolean> {
    // 清理訊息內容，移除可能導致 shell 錯誤的特殊字元
    const content = msg.content.trim().replace(/[`'"]/g, '');

    // 檢查是否為指令（以 / 開頭）
    const isCommand = content.startsWith('/');
    const userId = msg.sender.id;

    // 互動進行中時，只允許白名單指令
    const { interactionGuard } = await import('../services/interaction-guard.js');
    const guardState = interactionGuard.getState(userId);
    if (guardState && isCommand && !interactionGuard.isCommandAllowed(userId, content)) {
      await deps.connector.sendMessage(
        msg.chatId || userId,
        `⏳ 你目前正在「${guardState.kind}」流程中，請先完成或輸入 /abort 取消後再試。`
      );
      return true;
    }

    for (const command of this.commands) {
      if (command.match(content)) {
        await command.execute({
          msg,
          userId,
          content,
          connector: deps.connector,
          memory: deps.memory,
          scheduler: deps.scheduler,
          requestNewSession: deps.requestNewSession
        });
        return true;
      }
    }

    // 白名單指令：保留給底層 CLI/Agent 處理，不在 CommandRouter 擋下
    if (isCommand && this.isPassthroughCommand(content)) {
      return false;
    }

    // 如果是指令但沒有匹配到任何已註冊的指令，回傳錯誤訊息
    if (isCommand) {
      await deps.connector.sendMessage(
        msg.sender.id,
        '❌ 未知指令。請使用 /start 查看可用指令列表。'
      );
      return true;
    }

    return false;
  }

  isPassthroughCommand(content: string): boolean {
    const token = content.split(/\s+/)[0] || '';
    const baseCommand = token.split('@')[0] || '';
    const whitelist = this.loadPassthroughCommandWhitelist();
    return whitelist.has(baseCommand);
  }

  private loadPassthroughCommandWhitelist(): Set<string> {
    try {
      if (!fs.existsSync('ai-config.yaml')) {
        return this.defaultPassthroughCommandWhitelist;
      }

      const fileContent = fs.readFileSync('ai-config.yaml', 'utf8');
      const config = yaml.load(fileContent) as
        | {
            passthrough_commands?: unknown;
          }
        | undefined;
      const commands = config?.passthrough_commands;

      if (!Array.isArray(commands) || commands.length === 0) {
        return this.defaultPassthroughCommandWhitelist;
      }

      const normalized = commands
        .filter((item): item is string => typeof item === 'string')
        .map((item) => item.trim())
        .filter((item) => item.startsWith('/'));

      return normalized.length > 0 ? new Set(normalized) : this.defaultPassthroughCommandWhitelist;
    } catch {
      return this.defaultPassthroughCommandWhitelist;
    }
  }

  private registerDefaultCommands(): void {
    this.registerCommand({
      name: 'start',
      match: (content) => content === '/start',
      execute: async ({ msg, userId, connector }) => {
        const version = readAppVersion();
        const versionSuffix = version && version !== 'unknown' ? ` (v${version})` : '';

        const panelLines =
          this.panel !== null
            ? [
                '- /panel：開啟模型設定面板（透過 Cloudflare Tunnel 按需建立 Mini App，私聊限定；點輸入框旁「模型設定」按鈕進入，30 分鐘無操作自動關閉）',
                '- /panel_close：立即關閉面板入口並恢復選單'
              ]
            : ['- /panel：模型設定面板（目前未啟用，需設定 `PANEL_ENABLED=true`）'];

        const passthroughList = Array.from(this.loadPassthroughCommandWhitelist());
        const passthroughSection =
          passthroughList.length > 0
            ? [
                '⚡ **CLI 直通指令**',
                `- ${passthroughList.join('、')}：直接轉交底層 Opencode CLI 處理`
              ].join('\n')
            : '';

        const helpMessage = [
          `🤖 **歡迎使用 TeleNexus${versionSuffix}**\n\n我是您的 AI 助理，隨時準備協助您。`,
          [
            '🛠 **基本指令**',
            '- /start：顯示此說明訊息',
            '- /new：下一則訊息使用新會話（不接續 CLI 舊 session）',
            '- /reset：清除 AI 短期記憶（Context Window）',
            '- /abort：中止當前正在執行的任務並清空佇列',
            '- /reflect：手動觸發一次追蹤分析',
            '- `/send_file 路徑 | 說明`：回傳伺服器上的檔案到 Telegram'
          ].join('\n'),
          [
            '🤖 **模型管理**',
            '- /model：顯示目前使用的模型與來源',
            '- /models：列出可用模型（篩選供應商可用 `/models [provider]`，例如 `/models opencode`）',
            '- `/set_model [model-id]`：切換使用模型（寫入 override）',
            '- /reset_model：清除 override，恢復基礎設定',
            ...panelLines
          ].join('\n'),
          passthroughSection,
          [
            '📅 **排程管理**',
            '- 新增：`/add_schedule 名稱 | Cron表達式 | 提示詞`',
            '  範例：`/add_schedule 早安問候 | 0 9 * * * | 跟我說早安並報告天氣`',
            '- 查看：/list_schedules',
            '- 刪除：`/remove_schedule [ID]`（範例：`/remove_schedule 1`）'
          ].join('\n'),
          '若有任何問題，直接跟我說即可！'
        ]
          .filter(Boolean)
          .join('\n\n');

        await connector.sendMessage(msg.chatId || userId, helpMessage);
      }
    });

    this.registerCommand({
      name: 'reset',
      match: (content) => content === '/reset',
      execute: async ({ userId, connector, memory }) => {
        memory.clear(userId);
        await connector.sendMessage(userId, '🧹 記憶已清除。');
      }
    });

    this.registerCommand({
      name: 'new',
      match: (content) => content === '/new',
      execute: async ({ userId, connector, requestNewSession }) => {
        requestNewSession(userId);
        await connector.sendMessage(
          userId,
          '🆕 已建立新會話。下一則訊息將使用新的 CLI session（不接續上一段對話）。'
        );
      }
    });

    this.registerCommand({
      name: 'send_file',
      match: (content) => content === '/send_file' || content.startsWith('/send_file '),
      execute: async ({ userId, connector, content }) => {
        const raw = content.slice('/send_file '.length).trim();
        if (!raw) {
          await connector.sendMessage(
            userId,
            '❌ 格式錯誤。使用：/send_file 路徑 | 說明（可省略）'
          );
          return;
        }

        const [rawPathPart, rawCaptionPart] = raw.split('|');
        const pathPart = (rawPathPart || '').trim();
        const caption = (rawCaptionPart || '').trim();

        if (!pathPart) {
          await connector.sendMessage(userId, '❌ 請提供檔案路徑。');
          return;
        }

        const projectDir = resolveProjectDir();
        const resolvedPath = path.isAbsolute(pathPart)
          ? path.resolve(pathPart)
          : path.resolve(projectDir, pathPart);
        const normalizedProjectDir = path.resolve(projectDir);
        const normalizedTempDir = path.resolve(normalizedProjectDir, 'workspace', 'temp');

        if (!resolvedPath.startsWith(normalizedProjectDir + path.sep)) {
          await connector.sendMessage(userId, '❌ 安全限制：只能傳送專案目錄內的檔案。');
          return;
        }

        if (
          this.sendFileStrictTempOnly &&
          !(
            resolvedPath === normalizedTempDir ||
            resolvedPath.startsWith(normalizedTempDir + path.sep)
          )
        ) {
          await connector.sendMessage(
            userId,
            '❌ 目前為嚴格模式：僅允許傳送 workspace/temp/ 內檔案。'
          );
          return;
        }

        if (!fs.existsSync(resolvedPath)) {
          await connector.sendMessage(userId, `❌ 找不到檔案：${resolvedPath}`);
          return;
        }

        const stat = fs.statSync(resolvedPath);
        if (!stat.isFile()) {
          await connector.sendMessage(userId, '❌ 指定路徑不是檔案。');
          return;
        }

        if (stat.size > this.maxSendFileBytes) {
          await connector.sendMessage(
            userId,
            `❌ 檔案過大（${Math.ceil(stat.size / 1024 / 1024)}MB）。目前上限為 ${Math.floor(this.maxSendFileBytes / 1024 / 1024)}MB。`
          );
          return;
        }

        await connector.sendFile(userId, resolvedPath, caption || undefined);
      }
    });

    this.registerCommand({
      name: 'list_schedules',
      match: (content) => content === '/list_schedules',
      execute: async ({ userId, connector, scheduler }) => {
        const schedules = scheduler.listSchedules(userId);
        if (schedules.length === 0) {
          await connector.sendMessage(userId, '📋 目前沒有任何排程。');
          return;
        }

        const list = schedules
          .map(
            (schedule, idx) =>
              `${idx + 1}. [ID: ${schedule.id}] ${schedule.name}\n   ⏰ Cron: ${schedule.cron}\n   📝 Prompt: ${schedule.prompt}\n   ${schedule.is_active ? '✅ 啟用中' : '❌ 已停用'}`
          )
          .join('\n\n');
        await connector.sendMessage(userId, `📋 您的排程列表：\n\n${list}`);
      }
    });

    this.registerCommand({
      name: 'remove_schedule',
      match: (content) => content === '/remove_schedule' || content.startsWith('/remove_schedule '),
      execute: async ({ userId, connector, scheduler, content }) => {
        const parts = content.split(' ');
        if (parts.length !== 2) {
          await connector.sendMessage(userId, '❌ 格式錯誤。使用範例：/remove_schedule 1');
          return;
        }
        const id = Number.parseInt(parts[1]!, 10);
        if (Number.isNaN(id)) {
          await connector.sendMessage(userId, '❌ ID 必須是數字。');
          return;
        }
        try {
          scheduler.removeSchedule(id);
          await connector.sendMessage(userId, `✅ 已刪除排程 #${id}`);
        } catch (error) {
          const errMsg = error instanceof Error ? error.message : String(error);
          await connector.sendMessage(userId, `❌ 刪除失敗：${errMsg}`);
        }
      }
    });

    this.registerCommand({
      name: 'add_schedule',
      match: (content) => content === '/add_schedule' || content.startsWith('/add_schedule '),
      execute: async ({ userId, connector, scheduler, content }) => {
        const { interactionGuard } = await import('../services/interaction-guard.js');
        const raw = content.slice('/add_schedule '.length).trim();
        const parts = raw.split('|').map((part) => part.trim());
        if (parts.length !== 3) {
          await connector.sendMessage(
            userId,
            '❌ 格式錯誤。使用範例：\n/add_schedule 早安問候|0 9 * * *|早安！今天天氣如何？'
          );
          return;
        }
        const [name, cron, prompt] = parts;
        interactionGuard.start(userId, {
          kind: 'add_schedule',
          expectedInput: 'processing',
          allowedCommands: ['/abort', '/help'],
          expiresInMs: 30_000
        });
        try {
          const id = scheduler.addSchedule(userId, name!, cron!, prompt!);
          await connector.sendMessage(userId, `✅ 成功新增排程 #${id}：${name}`);
        } catch (error) {
          const errMsg = error instanceof Error ? error.message : String(error);
          await connector.sendMessage(userId, `❌ 新增失敗：${errMsg}`);
        } finally {
          interactionGuard.clear(userId, 'add_schedule_done');
        }
      }
    });
    this.registerCommand({
      name: 'reflect',
      match: (content) => content === '/reflect',
      execute: async ({ userId, connector, scheduler }) => {
        const msgId = await connector.sendPlaceholder(userId, '🔍 分析中...');
        try {
          // 手動觸發追蹤，並傳入 msgId 以便編輯回應
          await scheduler.triggerReflection(userId, 'manual', msgId);
        } catch (error) {
          console.error('Reflection error:', error);
          if (msgId) {
            await connector.editMessage(userId, msgId, '❌ 追蹤分析失敗，請檢查系統日誌。');
          } else {
            await connector.sendMessage(userId, '❌ 追蹤分析失敗，請檢查系統日誌。');
          }
        }
      }
    });

    this.registerCommand({
      name: 'model',
      match: (content) => content === '/model',
      execute: async ({ userId, connector }) => {
        // 與實際呼叫同一套合併規則（issue 0030 SCN-006），任一檔不合法時照規則改用另一個檔。
        const state = readModelState();
        if (state.source === 'override') {
          await connector.sendMessage(
            userId,
            `🤖 目前使用模型：\`${state.model}\`（override）\n📄 基礎設定：\`${state.baseModel || '未設定'}\``
          );
        } else {
          await connector.sendMessage(
            userId,
            `🤖 目前使用模型：\`${state.model || '未設定（使用 opencode 預設）'}\`（base config）`
          );
        }
      }
    });

    this.registerCommand({
      name: 'models',
      match: (content) => content === '/models' || content.startsWith('/models '),
      execute: async ({ userId, connector, content }) => {
        const providerFilter = content.slice('/models'.length).trim();
        const msgId = await connector.sendPlaceholder(userId, '🔍 載入模型清單中...');
        const send = async (text: string) => {
          if (msgId) await connector.editMessage(userId, msgId, text);
          else await connector.sendMessage(userId, text);
        };
        const listed = await listModels(providerFilter ? { provider: providerFilter } : {});
        if (!listed.ok) {
          await send(`❌ 無法取得模型清單：${listed.error}`);
          return;
        }
        const models = listed.models.map((m) => m.id);
        if (models.length === 0) {
          await send(
            providerFilter
              ? `❌ 找不到 provider「${providerFilter}」的模型。`
              : '❌ 無法取得模型清單。'
          );
          return;
        }
        const MAX_DISPLAY = 40;
        const displayed = models.slice(0, MAX_DISPLAY);
        const hasMore = models.length > MAX_DISPLAY;
        const list = displayed.map((m) => `• \`${m}\``).join('\n');
        const header = providerFilter
          ? `📋 **${providerFilter}** 模型列表（共 ${models.length} 個）`
          : `📋 可用模型列表（共 ${models.length} 個）`;
        const footer = hasMore
          ? `\n\n_...還有 ${models.length - MAX_DISPLAY} 個。使用 \`/models <provider>\` 篩選，例如 \`/models opencode\`_`
          : '';
        await send(`${header}\n\n${list}${footer}`);
      }
    });

    this.registerCommand({
      name: 'set_model',
      match: (content) => content === '/set_model' || content.startsWith('/set_model '),
      execute: async ({ userId, connector, content }) => {
        const modelId = content.slice('/set_model '.length).trim();
        const result = applyModel(modelId);
        if (!result.ok && result.error === 'invalid-model') {
          await connector.sendMessage(
            userId,
            '❌ 格式錯誤。使用範例：`/set_model nvidia/deepseek-ai/deepseek-v4-flash`'
          );
          return;
        }
        if (!result.ok) {
          const errMsg = 'message' in result ? result.message : result.error;
          await connector.sendMessage(userId, `❌ 更新失敗：${errMsg}`);
          return;
        }
        const fromStr = result.previous ? `\`${result.previous}\`` : '（base config）';
        await connector.sendMessage(
          userId,
          `✅ 模型已切換：${fromStr} → \`${modelId}\`\n下一則訊息生效。`
        );
      }
    });

    this.registerCommand({
      name: 'reset_model',
      match: (content) => content === '/reset_model',
      execute: async ({ userId, connector }) => {
        const result = resetModel();
        if (!result.ok) {
          await connector.sendMessage(userId, `❌ 清除失敗：${result.message}`);
          return;
        }
        if (!result.changed) {
          await connector.sendMessage(
            userId,
            'ℹ️ 目前沒有 override，已使用 base config 的模型設定。'
          );
          return;
        }
        await connector.sendMessage(
          userId,
          `✅ 已清除模型 override（\`${result.previous || '?'}\`），恢復使用 base config 設定。`
        );
      }
    });

    this.registerCommand({
      name: 'panel',
      match: (content) => content === '/panel',
      execute: async ({ msg, userId, connector }) => {
        const denied = this.panelDenied(msg, userId);
        if (denied) {
          await connector.sendMessage(msg.chatId || userId, denied);
          return;
        }
        const result = await this.panel!.open();
        if (!result.ok) {
          await connector.sendMessage(
            userId,
            `❌ 無法開啟模型設定面板：${result.message}\n沒有發布新入口。`
          );
          return;
        }
        await connector.sendMessage(
          userId,
          result.reused
            ? '🔧 模型設定面板的入口仍然有效，請點輸入框旁的「模型設定」選單按鈕開啟。'
            : [
                '🔧 模型設定面板已開啟：請點輸入框旁的「模型設定」選單按鈕進入。',
                '入口 30 分鐘沒有操作會自動關閉，也可以用 /panel_close 立即關閉。',
                '之前送出的面板網址或按鈕不會跟著更新，請一律從選單按鈕進入。'
              ].join('\n')
        );
      }
    });

    this.registerCommand({
      name: 'panel_close',
      match: (content) => content === '/panel_close',
      execute: async ({ msg, userId, connector }) => {
        const denied = this.panelDenied(msg, userId);
        if (denied) {
          await connector.sendMessage(msg.chatId || userId, denied);
          return;
        }
        const { wasOpen } = await this.panel!.close('manual');
        await connector.sendMessage(
          userId,
          wasOpen
            ? '✅ 模型設定面板的入口已關閉，選單已恢復。'
            : 'ℹ️ 模型設定面板目前沒有開啟（已確認 Tunnel 停止、選單恢復）。'
        );
      }
    });

    this.registerCommand({
      name: 'abort',
      match: (content) => /^\/abort(\s|$)/i.test(content),
      execute: async ({ userId, connector, msg }) => {
        const { executionQueue } = await import('./execution-queue.js');
        const { interactionGuard } = await import('../services/interaction-guard.js');
        interactionGuard.clear(userId, 'abort');
        const ok = executionQueue.cancel(userId);
        const reply = ok ? '⏹️ 已中止當前任務並清空佇列。' : 'ℹ️ 目前沒有正在執行的任務。';
        await connector.sendMessage(msg.chatId || userId, reply);
      }
    });
  }
}
