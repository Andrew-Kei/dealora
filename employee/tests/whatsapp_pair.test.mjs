// The pairing step of `dealora whatsapp` (employee/whatsapp_pair.mjs): what it adds to a Baileys
// before 7.2.0 while a code is on screen. The socket is a fake; Baileys itself is not loaded.
//
//   node --test employee/tests/whatsapp_pair.test.mjs

import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { EventEmitter } from 'node:events';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { FIXED_IN, answerRefresh, line, makeScreen, olderThan, watchPasskey, withSecret } from '../whatsapp_pair.mjs';

const SCRIPT = fileURLToPath(new URL('../whatsapp_pair.mjs', import.meta.url));
const CODE = 'https://wa.me/settings/linked_devices#2@first,NOISE=,IDENTITY=,OLD=,1';

function fakeSocket() {
  const sock = { ws: new EventEmitter(), ev: new EventEmitter(), sent: [], saved: [] };
  sock.sendNode = async (node) => { sock.sent.push(node); };
  sock.ev.on('creds.update', (update) => sock.saved.push(update));
  return sock;
}

// as Baileys hands out a frame: the listeners for its type first, then those for every notification
function deliver(sock, node) {
  sock.ws.emit(`CB:notification,type:${node.attrs.type}`, node);
  sock.ws.emit('CB:notification', node);
}

function notification(type, child, attrs = {}) {
  return { tag: 'notification', attrs: { from: 's.whatsapp.net', type, id: '4242', t: '1797178881', ...attrs }, content: child ? [{ tag: child, attrs: {} }] : undefined };
}

function pairing(creds = { advSecretKey: 'OLD=' }) {
  const drawn = [];
  const screen = makeScreen(creds, (qr, note) => drawn.push(note ? [qr, note] : [qr]));
  const sock = fakeSocket();
  let made = 0;
  answerRefresh(sock, creds, screen, { newSecret: () => `NEW${made += 1}=` });
  return { creds, drawn, screen, sock };
}

test('a refresh while a code is on screen: a new secret, saved, the same code drawn again with it, and the ack', async () => {
  const { creds, drawn, screen, sock } = pairing();
  screen.show(CODE);
  deliver(sock, notification('companion_reg_refresh', 'companion_reg_refresh'));
  await new Promise(setImmediate);
  assert.equal(creds.advSecretKey, 'NEW1=');
  assert.deepEqual(sock.saved, [{ advSecretKey: 'NEW1=' }]);
  assert.deepEqual(drawn, [[CODE], [CODE.replace('OLD=', 'NEW1='), 'scan_again']]);
  assert.deepEqual(sock.sent, [{ tag: 'ack', attrs: { id: '4242', to: 's.whatsapp.net', class: 'notification', type: 'companion_reg_refresh' } }]);
});

test('the other form WhatsApp Web accepts rotates too, and the codes Baileys emits later carry the new secret', () => {
  const { drawn, screen, sock } = pairing();
  screen.show(CODE);
  deliver(sock, notification('companion_reg_refresh', 'pair-device-rotate-qr'));
  screen.show(CODE.replace('2@first', '2@second'));           // the next ref, with the secret Baileys read at the start
  assert.equal(drawn.at(-1)[0], 'https://wa.me/settings/linked_devices#2@second,NOISE=,IDENTITY=,NEW1=,1');
  deliver(sock, notification('companion_reg_refresh', 'companion_reg_refresh'));
  assert.equal(drawn.at(-1)[0], 'https://wa.me/settings/linked_devices#2@second,NOISE=,IDENTITY=,NEW2=,1');
});

test('a refresh without an expected child changes nothing, and is still acknowledged', async () => {
  const warned = [];
  const creds = { advSecretKey: 'OLD=' };
  const drawn = [];
  const screen = makeScreen(creds, (qr) => drawn.push(qr));
  const sock = fakeSocket();
  answerRefresh(sock, creds, screen, { warn: (text) => warned.push(text) });
  screen.show(CODE);
  deliver(sock, notification('companion_reg_refresh', 'something-else'));
  await new Promise(setImmediate);
  assert.deepEqual([creds.advSecretKey, drawn.length, sock.saved], ['OLD=', 1, []]);
  assert.equal(sock.sent.length, 1);
  assert.match(warned[0], /without an expected child \(something-else\)/);
});

test('once linked, a refresh is left alone and Baileys acknowledges for itself', async () => {
  const { creds, drawn, sock } = pairing({ advSecretKey: 'OLD=', me: { id: '85298765432:7@s.whatsapp.net' } });
  deliver(sock, notification('companion_reg_refresh', 'companion_reg_refresh'));
  deliver(sock, notification('devices', 'add'));
  await new Promise(setImmediate);
  assert.deepEqual([creds.advSecretKey, drawn, sock.saved, sock.sent], ['OLD=', [], [], []]);
});

test('every notification before linking is acknowledged as Baileys builds an ack', async () => {
  const { sock } = pairing();
  deliver(sock, notification('w:gp2', 'add', { from: '1203630@g.us', participant: '85291234567@s.whatsapp.net' }));
  await new Promise(setImmediate);
  assert.deepEqual(sock.sent, [{ tag: 'ack', attrs: { id: '4242', to: '1203630@g.us', class: 'notification', participant: '85291234567@s.whatsapp.net', type: 'w:gp2' } }]);
});

test('an ack that cannot be sent is reported, not thrown', async () => {
  const warned = [];
  const creds = { advSecretKey: 'OLD=' };
  const sock = fakeSocket();
  sock.sendNode = async () => { throw new Error('Connection Closed'); };
  answerRefresh(sock, creds, makeScreen(creds, () => {}), { warn: (text) => warned.push(text) });
  deliver(sock, notification('companion_reg_refresh', 'companion_reg_refresh'));
  await new Promise(setImmediate);
  assert.match(warned.join('\n'), /could not acknowledge a companion_reg_refresh notification: Connection Closed/);
});

test('a refresh before any code is on screen saves the secret and draws nothing', () => {
  const { creds, drawn, sock } = pairing();
  deliver(sock, notification('companion_reg_refresh', 'companion_reg_refresh'));
  assert.deepEqual([creds.advSecretKey, drawn, sock.saved], ['NEW1=', [], [{ advSecretKey: 'NEW1=' }]]);
});

test(`a Baileys before ${FIXED_IN} needs this; ${FIXED_IN} and later handle the refresh themselves`, () => {
  for (const version of ['7.0.0-rc13', '7.0.0-rc.9', '7.0.0', '7.1.1', '7.2.0-rc.1', '6.7.24', '', undefined, 'latest']) {
    assert.ok(olderThan(version, FIXED_IN), String(version));
  }
  for (const version of ['7.2.0', '7.2.1', '7.10.0', '8.0.0', 'v7.2.0']) {
    assert.ok(!olderThan(version, FIXED_IN), version);
  }
});

test('the secret is the fourth field of a code; anything else is left as it is', () => {
  assert.equal(withSecret('ref,noise,identity,adv', 'new'), 'ref,noise,identity,new');
  assert.equal(withSecret(CODE, ''), CODE);
  assert.equal(withSecret('not a code', 'new'), 'not a code');
});

test('a passkey request from WhatsApp is noticed; one from anyone else is not', () => {
  const sock = fakeSocket();
  let asked = 0;
  watchPasskey(sock, () => { asked += 1; });
  deliver(sock, notification('passkey_prologue_request', 'prologue', { from: '85291234567@s.whatsapp.net' }));
  assert.equal(asked, 0);
  deliver(sock, notification('passkey_prologue_request', 'prologue'));
  assert.equal(asked, 1);
});

test('lines come in the boss\'s language, English when there is none', () => {
  assert.equal(line('reconnecting', 'zh', { code: 428 }), '连接断了（428），3 秒后重新连接……');
  assert.equal(line('logged_out', 'fr'), 'WhatsApp logged this link out.');
});

test('without the bridge\'s packages it says so and exits 1', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'dealora-pair-'));
  const run = spawnSync(process.execPath, [SCRIPT, '--bridge', folder, '--session', path.join(folder, 'session'), '--lang', 'zh'],
    { encoding: 'utf8' });
  assert.equal(run.status, 1);
  assert.match(run.stderr, /^找不到 WhatsApp 连接需要的组件（Cannot find module '@whiskeysockets\/baileys'/);
});

test('without a bridge or a session folder it shows how to run it', () => {
  const run = spawnSync(process.execPath, [SCRIPT, '--session', 'x'], { encoding: 'utf8' });
  assert.equal(run.status, 2);
  assert.match(run.stderr, /^usage: whatsapp_pair\.mjs --bridge DIR --session DIR/);
});
