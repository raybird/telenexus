import test from 'node:test';
import assert from 'node:assert/strict';
import { TelegramConnector } from '../../src/connectors/telegram.js';
import type { BotCommandSpec } from '../../src/types/index.js';

function createConnector() {
  const calls: Array<readonly BotCommandSpec[]> = [];
  const connector = new TelegramConnector('test-token', ['424242']);
  (connector as unknown as { bot: unknown }).bot = {
    telegram: {
      async setMyCommands(commands: readonly BotCommandSpec[]) {
        calls.push(commands);
        return true;
      }
    }
  };
  return { connector, calls };
}

test('syncBotCommands 以 BotCommand[] 陣列呼叫 bot.telegram.setMyCommands', async () => {
  const { connector, calls } = createConnector();
  const input: BotCommandSpec[] = [
    { command: 'start', description: '顯示說明' },
    { command: 'panel', description: '開啟模型設定面板' }
  ];

  await connector.syncBotCommands(input);

  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], input);
});

test('syncBotCommands 會正規化前導斜線與大小寫、過濾非法與空描述、去重並裁切超過 256 字元的描述', async () => {
  const { connector, calls } = createConnector();
  const longDesc = '長'.repeat(300);

  await connector.syncBotCommands([
    { command: '/Start', description: ' 顯示說明 ' },
    { command: 'start', description: '重複指令應略過' },
    { command: '/bad-name', description: '含連字號非法' },
    { command: 'empty_desc', description: '   ' },
    { command: 'long_desc', description: longDesc }
  ]);

  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], [
    { command: 'start', description: '顯示說明' },
    { command: 'long_desc', description: '長'.repeat(256) }
  ]);
});

test('syncBotCommands 收到空陣列或全部為非法項目時不呼叫 setMyCommands', async () => {
  const { connector, calls } = createConnector();

  await connector.syncBotCommands([]);
  await connector.syncBotCommands([
    { command: '/bad-name', description: 'invalid' },
    { command: 'valid_name', description: '   ' },
    { command: 'too_long_' + 'a'.repeat(30), description: 'over 32 chars' }
  ]);

  assert.equal(calls.length, 0);
});
