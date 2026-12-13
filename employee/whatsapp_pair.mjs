#!/usr/bin/env node
// Links a spare WhatsApp number to her by QR code: the pairing step of `dealora whatsapp`.
//
//   node whatsapp_pair.mjs --bridge DIR --session DIR [--lang zh-hant|zh|en] [--passkey-browser EXECUTABLE]
//
// --bridge is the agent runtime's WhatsApp bridge with its npm packages installed. This pairs with the
// Baileys library installed there, the one that bridge runs her link with, so the session folder ends
// up the way it reads it. The bridge's files are only read, never changed.
//
// Why not the bridge's own pairing (bridge.js --pair-only): the runtime pins Baileys 7.0.0-rc13. Since
// July 2026 WhatsApp answers a scan by sending the computer a companion_reg_refresh notification that
// retires the secret the QR code carries. rc13 ignores it, and cannot even acknowledge it before
// pairing, so the code on screen keeps the retired secret and every scan ends on the phone with
// "couldn't link device". Baileys 7.2.0 handles it (WhiskeySockets/Baileys#3020). With an older
// Baileys this does what WhatsApp Web does: a new secret, the same code drawn again with it, and the
// acknowledgement. So the first scan can fail; the code drawn after it links.
//
// Exit 0 once linked; 1 when it did not link, with the reason.

import { randomBytes } from 'node:crypto';
import { readFileSync, realpathSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { createInterface } from 'node:readline/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const FIXED_IN = '7.2.0';                        // the first Baileys that handles the refresh itself
export const REFRESH_CHILDREN = ['companion_reg_refresh', 'pair-device-rotate-qr'];
const BROWSER = ['Hermes Agent', 'Chrome', '120.0'];   // as the runtime's bridge: the phone lists the link as "Hermes Agent"
const RETRY = new Set([408, 428, 503, 515]);           // closes a reconnect can fix: codes used up, network, service, restart after the scan
const SERVER = ['s.whatsapp.net', '@s.whatsapp.net'];

const LINES = {
  scan_again: {
    'zh-hant': 'WhatsApp 換了一張碼。手機上如果顯示無法連結，請掃這一張：',
    zh: 'WhatsApp 换了一张码。手机上如果显示无法关联，请扫这一张：',
    en: "WhatsApp asked for a new code. If your phone said it couldn't link, scan this one:",
  },
  linking: {
    'zh-hant': '手機已確認，正在完成連結……',
    zh: '手机已确认，正在完成关联……',
    en: 'The phone accepted it; finishing the link…',
  },
  reconnecting: {
    'zh-hant': '連線斷了（{code}），3 秒後重新連線……',
    zh: '连接断了（{code}），3 秒后重新连接……',
    en: 'The connection dropped ({code}); connecting again in 3 seconds…',
  },
  closed: {
    'zh-hant': 'WhatsApp 在連結完成前關閉了連線（{detail}）。',
    zh: 'WhatsApp 在关联完成前关闭了连接（{detail}）。',
    en: 'WhatsApp closed the connection before linking ({detail}).',
  },
  logged_out: {
    'zh-hant': 'WhatsApp 登出了這個連結。',
    zh: 'WhatsApp 退出了这个关联。',
    en: 'WhatsApp logged this link out.',
  },
  no_parts: {
    'zh-hant': '找不到 WhatsApp 連接需要的元件（{detail}）。',
    zh: '找不到 WhatsApp 连接需要的组件（{detail}）。',
    en: "The WhatsApp bridge's packages are missing ({detail}).",
  },
  passkey_needed: {
    'zh-hant': 'WhatsApp 要這個號碼的通行密鑰。再執行一次 dealora whatsapp --passkey-browser，後面加上本機 Chrome 或 Edge 的路徑。',
    zh: 'WhatsApp 要这个号码的通行密钥。再运行一次 dealora whatsapp --passkey-browser，后面加上本机 Chrome 或 Edge 的路径。',
    en: 'WhatsApp asks this number for its passkey. Run dealora whatsapp --passkey-browser again, followed by the path of a local Chrome or Edge.',
  },
  passkey_browser: {
    'zh-hant': '請在打開的瀏覽器視窗裡完成通行密鑰驗證。',
    zh: '请在打开的浏览器窗口里完成通行密钥验证。',
    en: 'Complete the passkey check in the browser window.',
  },
  passkey_code: {
    'zh-hant': '手機上顯示的也是 {code} 嗎？[y/N] ',
    zh: '手机上显示的也是 {code} 吗？[y/N] ',
    en: 'Does your phone show {code} too? [y/N] ',
  },
  passkey_failed: {
    'zh-hant': '通行密鑰驗證沒有通過（{detail}）。',
    zh: '通行密钥验证没有通过（{detail}）。',
    en: 'The passkey check failed ({detail}).',
  },
  no_passkey: {
    'zh-hant': '這個版本的 WhatsApp 連接不支援通行密鑰（{detail}）。',
    zh: '这个版本的 WhatsApp 连接不支持通行密钥（{detail}）。',
    en: "This runtime's WhatsApp bridge has no passkey support ({detail}).",
  },
};

/** The line *key* in *lang* (English when there is none), with *values* filled in. */
export function line(key, lang, values = {}) {
  const texts = LINES[key];
  return (texts[lang] ?? texts.en).replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ''));
}

function parts(version) {
  const match = /^v?(\d+)\.(\d+)\.(\d+)(-\S+)?$/.exec(String(version ?? '').trim());
  return match ? { numbers: match.slice(1, 4).map(Number), prerelease: Boolean(match[4]) } : null;
}

/** True when Baileys *version* comes before *than* (a prerelease before its release). A version that
 *  cannot be read counts as older, so the fix is applied. */
export function olderThan(version, than) {
  const a = parts(version);
  const b = parts(than);
  if (!a || !b) return true;
  for (let i = 0; i < 3; i += 1) {
    if (a.numbers[i] !== b.numbers[i]) return a.numbers[i] < b.numbers[i];
  }
  return a.prerelease && !b.prerelease;
}

/** The pairing code *qr* with *secret* as its adv secret, the fourth of its comma-separated fields. */
export function withSecret(qr, secret) {
  const start = qr.indexOf('#') + 1;
  const fields = qr.slice(start).split(',');
  if (!secret || fields.length < 4) return qr;
  fields[3] = secret;
  return qr.slice(0, start) + fields.join(',');
}

/** The acknowledgement of *node*, as Baileys builds it for anything but a message. */
export function ackFor(node) {
  const { id, from, type, participant, recipient } = node.attrs;
  const attrs = { id, to: from, class: node.tag };
  if (participant) attrs.participant = participant;
  if (recipient) attrs.recipient = recipient;
  if (type) attrs.type = type;
  return { tag: 'ack', attrs };
}

/** The code on screen, drawn with the adv secret *creds* hold now, as WhatsApp Web does. (An old
 *  Baileys puts the secret it read when pairing began into every code it emits.) */
export function makeScreen(creds, draw) {
  let shown = '';
  return {
    show(qr) {
      shown = withSecret(qr, creds.advSecretKey);
      draw(shown);
    },
    again(note) {
      if (!shown) return;
      shown = withSecret(shown, creds.advSecretKey);
      draw(shown, note);
    },
  };
}

/** What a Baileys before 7.2.0 leaves out while a code is on screen. On companion_reg_refresh: a new
 *  adv secret, saved, and the code drawn again with it (the same ref, which has not expired). And the
 *  acknowledgement of every notification, which it cannot send before pairing (it reads creds.me). */
export function answerRefresh(sock, creds, screen, { newSecret = () => randomBytes(32).toString('base64'), warn = () => {} } = {}) {
  sock.ws.on('CB:notification,type:companion_reg_refresh', (node) => {
    if (creds.me) return;              // linked: the link is checked against the secret it was made with
    const children = Array.isArray(node.content) ? node.content.map((child) => child.tag) : [];
    if (!children.some((tag) => REFRESH_CHILDREN.includes(tag))) {
      warn(`companion_reg_refresh without an expected child (${children.join(', ') || 'none'}), ignored`);
      return;
    }
    creds.advSecretKey = newSecret();
    sock.ev.emit('creds.update', { advSecretKey: creds.advSecretKey });
    screen.again('scan_again');
  });
  sock.ws.on('CB:notification', (node) => {
    if (creds.me) return;              // from here on Baileys acknowledges for itself
    Promise.resolve()
      .then(() => sock.sendNode(ackFor(node)))
      .catch((error) => warn(`could not acknowledge a ${node.attrs.type} notification: ${error?.message}`));
  });
}

/** Calls *onRequest* when WhatsApp asks for the number's passkey (with no browser here to answer it). */
export function watchPasskey(sock, onRequest) {
  sock.ws.on('CB:notification,type:passkey_prologue_request', (node) => {
    if (SERVER.includes(node.attrs.from)) onRequest();
  });
}

function packageVersion(entry) {
  for (let folder = path.dirname(entry); folder !== path.dirname(folder); folder = path.dirname(folder)) {
    try {
      const found = JSON.parse(readFileSync(path.join(folder, 'package.json'), 'utf8'));
      if (found.name === '@whiskeysockets/baileys') return found.version;
    } catch {
      // no package.json here: look further up
    }
  }
  return '';
}

/** The newest WhatsApp Web build that web.whatsapp.com or Baileys reports, else none (the library's). */
async function newestWaVersion(baileys) {
  const ask = (fetcher) => (typeof fetcher !== 'function' ? null : Promise.race([
    fetcher().catch(() => null),
    new Promise((resolve) => { setTimeout(resolve, 15_000, null).unref(); }),
  ]));
  const found = (await Promise.all([ask(baileys.fetchLatestWaWebVersion), ask(baileys.fetchLatestBaileysVersion)]))
    .filter((answer) => answer?.isLatest && Array.isArray(answer.version))
    .map((answer) => answer.version);
  return found.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).at(-1);
}

function options(argv) {
  const value = (name) => {
    const at = argv.indexOf(`--${name}`);
    return at >= 0 ? argv[at + 1] ?? '' : '';
  };
  return { bridge: value('bridge'), session: value('session'), lang: value('lang') || 'en', browser: value('passkey-browser') };
}

async function main() {
  const { bridge, session, lang, browser } = options(process.argv.slice(2));
  if (!bridge || !session) {
    console.error('usage: whatsapp_pair.mjs --bridge DIR --session DIR [--lang zh-hant|zh|en] [--passkey-browser EXECUTABLE]');
    process.exit(2);
  }
  const say = (key, values) => console.log(line(key, lang, values));
  const fail = (key, values) => {
    console.error(line(key, lang, values));
    process.exit(1);
  };

  const folder = path.resolve(bridge);
  const require = createRequire(path.join(folder, 'package.json'));
  let baileys; let qrcode; let pino; let version;
  try {
    const entry = require.resolve('@whiskeysockets/baileys');
    baileys = await import(pathToFileURL(entry).href);
    version = packageVersion(entry);
    qrcode = require('qrcode-terminal');
    pino = require('pino');
  } catch (error) {
    fail('no_parts', { detail: String(error?.message ?? error).split('\n')[0] });
  }
  const makeWASocket = baileys.makeWASocket ?? baileys.default;
  const fix = olderThan(version, FIXED_IN);

  let passkey = null;
  if (browser) {
    let flow;
    try {
      flow = await import(pathToFileURL(path.join(folder, 'passkey_socket.js')).href);
    } catch (error) {
      fail('no_passkey', { detail: String(error?.message ?? error).split('\n')[0] });
    }
    try {
      const signer = await flow.loadPasskeySigner(browser, { pairOnly: true, pairJson: false, isTTY: process.stdin.isTTY });
      passkey = { attach: flow.attachPasskeyFlow, signer };
    } catch (error) {
      fail('passkey_failed', { detail: String(error?.message ?? error) });
    }
  }
  const confirmCode = async (code, signal) => {
    const terminal = createInterface({ input: process.stdin, output: process.stdout });
    try {
      const answer = await terminal.question(line('passkey_code', lang, { code }), { signal });
      if (answer.trim().toLowerCase() !== 'y') throw new Error('the code was not confirmed');
    } finally {
      terminal.close();
    }
  };

  const { state, saveCreds } = await baileys.useMultiFileAuthState(session);
  const logger = pino({
    level: 'warn',
    hooks: {
      logMethod(inputs, method) {
        // Baileys failing to acknowledge before pairing: answerRefresh sends those acknowledgements
        if (fix && !state.creds.me && inputs.includes('failed to ack notification')) return undefined;
        return method.apply(this, inputs);
      },
    },
  });
  const wa = await newestWaVersion(baileys);
  const screen = makeScreen(state.creds, (qr, note) => {
    if (note) console.log(`\n${line(note, lang)}`);
    qrcode.generate(qr, { small: true }, (code) => process.stdout.write(`\n${code}\n`));
  });

  let finished = false;
  const start = () => {
    const sock = makeWASocket({
      ...(wa ? { version: wa } : {}),
      auth: state,
      logger,
      printQRInTerminal: false,
      browser: BROWSER,
      syncFullHistory: false,
      markOnlineOnConnect: false,
    });
    sock.ev.on('creds.update', saveCreds);
    if (fix) answerRefresh(sock, state.creds, screen, { warn: (text) => logger.warn(text) });
    if (passkey) passkey.attach(sock, { logger, signAssertion: passkey.signer, confirmCode });
    else watchPasskey(sock, () => fail('passkey_needed'));
    sock.ev.on('connection.update', async (update) => {
      if (finished) return;
      if (update.passkeyRequired) say('passkey_browser');
      if (update.passkeyError) {
        const { name, message } = update.passkeyError;
        fail('passkey_failed', { detail: `${name || 'Error'}: ${message || ''}` });
      }
      if (update.qr) screen.show(update.qr);
      if (update.connection === 'open') {
        finished = true;
        logger.level = 'silent';                       // linked: what Baileys syncs next is not for the boss's eyes
        await saveCreds();
        setTimeout(() => process.exit(0), 2000);       // as the bridge does: Baileys writes its last keys
      } else if (update.connection === 'close') {
        const error = update.lastDisconnect?.error;
        const code = error?.output?.statusCode;
        if (code === baileys.DisconnectReason.loggedOut) fail('logged_out');
        if (!RETRY.has(code)) fail('closed', { detail: `${code ?? 'no status'} ${error?.message ?? ''}`.trim() });
        if (code === 515) say('linking');
        else if (code !== 408) say('reconnecting', { code });   // 408: the codes ran out, new ones follow
        setTimeout(start, code === 515 ? 1000 : 3000);
      }
    });
  };
  start();
}

function invoked() {
  try {
    return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (invoked()) {
  main().catch((error) => {
    console.error(error?.stack || String(error));
    process.exit(1);
  });
}
