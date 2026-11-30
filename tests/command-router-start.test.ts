import test from 'node:test';
import assert from 'node:assert/strict';
import { CommandRouter } from '../src/core/command-router.js';
import { TelegramConnector } from '../src/connectors/telegram.js';
import { readAppVersion } from '../src/utils/app-version.js';

function makeStubConnector() {
  const sent: Array<[string, string]> = [];
  return {
    sent,
    connector: {
      name: 'stub',
      initialize: async () => {},
      sendMessage: async (chatId: string, text: string) => {
        sent.push([chatId, text]);
      },
      sendFile: async () => {},
      sendPlaceholder: async () => '',
      editMessage: async () => {},
      onMessage: () => {}
    }
  };
}

function makeMsg(
  content: string,
  opts: { userId?: string; chatId?: string; chatType?: 'private' | 'supergroup' } = {}
) {
  const userId = opts.userId ?? '424242';
  return {
    id: '1',
    chatId: opts.chatId ?? userId,
    content,
    sender: { id: userId, name: 'tester', platform: 'telegram' as const },
    timestamp: Date.now(),
    telegram: { updateId: 1, chatType: opts.chatType ?? 'private' }
  };
}

function createPanelTarget() {
  return {
    adminUserId: '424242',
    open: async () => ({ ok: true as const, url: 'https://a.trycloudflare.com', reused: false }),
    close: async () => ({ wasOpen: true })
  };
}

async function dispatchStart(router: CommandRouter, msg = makeMsg('/start')) {
  const { connector, sent } = makeStubConnector();
  const handled = await router.handleMessage(msg, {
    connector: connector as never,
    memory: {} as never,
    scheduler: {} as never,
    requestNewSession: () => {}
  });
  return { handled, sent };
}

test('/start 面板啟用時包含版本號、全部已註冊指令、passthrough 指令與 Mini App 說明', async () => {
  const router = new CommandRouter();
  router.setPanel(createPanelTarget());
  const { handled, sent } = await dispatchStart(router);

  assert.equal(handled, true);
  assert.equal(sent.length, 1);
  const text = sent[0]![1];

  const version = readAppVersion();
  if (version !== 'unknown') {
    assert.ok(text.includes(`(v${version})`), `expected version (v${version}) in:\n${text}`);
  }

  const registeredCommands = [
    '/start',
    '/new',
    '/reset',
    '/abort',
    '/reflect',
    '/send_file',
    '/model',
    '/models',
    '/set_model',
    '/reset_model',
    '/panel',
    '/panel_close',
    '/add_schedule',
    '/list_schedules',
    '/remove_schedule'
  ];
  for (const cmd of registeredCommands) {
    assert.ok(text.includes(cmd), `expected ${cmd} in /start output`);
  }

  for (const passthrough of ['/compress', '/compact', '/clear']) {
    assert.ok(text.includes(passthrough), `expected passthrough ${passthrough} in /start output`);
  }

  assert.match(text, /Cloudflare Tunnel/);
  assert.match(text, /模型設定/);
  assert.match(text, /30 分鐘/);

  const noArgCommands = [
    '/start',
    '/new',
    '/reset',
    '/abort',
    '/reflect',
    '/model',
    '/reset_model',
    '/panel',
    '/panel_close',
    '/list_schedules',
    '/compress',
    '/compact',
    '/clear'
  ];
  for (const cmd of noArgCommands) {
    assert.ok(!text.includes(`\`${cmd}\``), `command ${cmd} should not be wrapped in backticks`);
  }
  assert.doesNotMatch(
    text,
    /- `\/models`/,
    '/models summary line should not be wrapped in backticks'
  );
});

test('/start 透過 TelegramConnector 送出時正確轉為 HTML 且不誤觸 looksLikeHtml', async () => {
  const router = new CommandRouter();
  router.setPanel(createPanelTarget());

  const captured: Array<{ chatId: string; text: string; extra?: Record<string, unknown> }> = [];
  const connector = new TelegramConnector('test-token', ['424242']);
  (connector as unknown as { bot: unknown }).bot = {
    telegram: {
      async sendMessage(chatId: string, text: string, extra?: Record<string, unknown>) {
        captured.push({ chatId, text, extra });
        return { message_id: 1 };
      }
    }
  };

  const handled = await router.handleMessage(makeMsg('/start'), {
    connector,
    memory: {} as never,
    scheduler: {} as never,
    requestNewSession: () => {}
  });

  assert.equal(handled, true);
  assert.equal(captured.length, 1);
  const sent = captured[0]!;
  assert.equal(sent.extra?.parse_mode, 'HTML');
  assert.ok(sent.text.includes('<b>'), 'expected <b> tags in HTML output');
  assert.ok(sent.text.includes('<code>'), 'expected <code> tags in HTML output');
  assert.ok(!sent.text.includes('**'), 'unexpected unconverted markdown **');
  assert.ok(!sent.text.includes('<model-id>'), 'unexpected raw <model-id> tag');
});

test('/start 面板未啟用時標註未啟用且不含 /panel_close', async () => {
  const router = new CommandRouter();
  const { handled, sent } = await dispatchStart(router);

  assert.equal(handled, true);
  const text = sent[0]![1];
  assert.match(text, /未啟用/);
  assert.ok(!text.includes('/panel_close'), 'should omit /panel_close when panel is disabled');
});

test('/start 在群組執行時回覆到原群組 chatId', async () => {
  const router = new CommandRouter();
  const { handled, sent } = await dispatchStart(
    router,
    makeMsg('/start', { userId: '424242', chatId: '-100123', chatType: 'supergroup' })
  );

  assert.equal(handled, true);
  assert.equal(sent[0]![0], '-100123');
});

test('getBotCommands 依面板啟用狀態輸出合規、無重複的指令清單', () => {
  const enabledRouter = new CommandRouter();
  enabledRouter.setPanel(createPanelTarget());
  const enabledCommands = enabledRouter.getBotCommands();
  const enabledNames = enabledCommands.map((c) => c.command);

  assert.ok(enabledNames.includes('panel'));
  assert.ok(enabledNames.includes('panel_close'));
  for (const expected of [
    'start',
    'model',
    'models',
    'set_model',
    'reset_model',
    'new',
    'reset',
    'abort',
    'reflect',
    'send_file',
    'list_schedules',
    'add_schedule',
    'remove_schedule',
    'compress',
    'compact',
    'clear'
  ]) {
    assert.ok(enabledNames.includes(expected), `missing ${expected} in enabled getBotCommands()`);
  }

  assert.equal(new Set(enabledNames).size, enabledNames.length, 'duplicate commands found');
  for (const item of enabledCommands) {
    assert.match(item.command, /^[a-z0-9_]{1,32}$/);
    assert.ok(item.description.length > 0 && item.description.length <= 256);
  }

  const disabledRouter = new CommandRouter();
  const disabledNames = disabledRouter.getBotCommands().map((c) => c.command);
  assert.ok(!disabledNames.includes('panel'));
  assert.ok(!disabledNames.includes('panel_close'));
  assert.ok(disabledNames.includes('start'));
});
