# Configuration

Everything about your employee lives in one Hermes profile folder: `~/.dealora/hermes/profiles/dora`
after `install.sh` (or `<HERMES_HOME>/profiles/<profile>` if you installed into an existing Hermes).
Below, `dealora` is the command `install.sh` puts on your PATH.

## Setting her up

`dealora setup`, which the installer runs, asks on a terminal, in this order:

1. the language she uses with you (繁體中文, 简体中文 or English);
2. her model (below);
3. your mailbox (below);
4. your company;
5. who you are: her emails go out from your mailbox, in your name;
6. what she may say when a buyer asks about price;
7. how much she does a day: first emails, the currency she counts her spending in, and her daily cap;
8. Telegram or WhatsApp, for her to reach you on your phone (below; it can wait);
9. whether she starts by herself when you log in (`dealora service install`, see [deployment](deployment.md)).

Arrow keys choose and Enter keeps what is offered. Each step is saved as it is answered: stop half way
and run `dealora setup` again to carry on. Later runs ask only what is missing; `dealora setup --again`
goes through everything with your answers offered. One part at a time: `dealora model`, `dealora mail`,
`dealora telegram`, `dealora whatsapp`.
With a preset (below), the preset speaks for the company, so neither it nor the price is asked.

## The company profile

The answers about your company are written to `employee/company.json` in the profile. The job
description, the nine skills and the company notes are rendered from them.

| Answer | Used for |
|---|---|
| `company.name`, `company.website` | who she works for, in every email and report |
| `company.sells` | what she sells, in one sentence a buyer understands |
| `company.customers` | who buys it: the kinds of companies or organisations she looks for |
| `company.region` | where those customers are; also picks a region pack (below) |
| `company.proof` | what she may truthfully claim: customers she may name, numbers, awards |
| `timezone` | her clock: office hours, the daily review, every timestamp (an IANA name, e.g. `Asia/Singapore`) |
| `boss_language` | the language she uses with you: `en`, `zh-hant` (繁體) or `zh` (简体) |
| `goal.meeting`, `goal.per_week` | the first step a buyer should agree to (a call, a tasting, a site visit) and how many a week |
| `first_ask` | the one request in a first email (default: a `goal.meeting`) |
| `emails.language` | the language rule for her emails (default: the buyer's own language) |
| `owner.name`, `owner.title` | whose name her emails go out in (from your own mailbox) |
| `owner.signature` | the signature under each email (default: your name, title and company) |
| `pricing` | what she may say when a buyer asks about price (default: no figures; she proposes the first step to work it out). Her first emails never mention price |

Change them with `dealora setup --again` (every question, your current answers offered), or one at a
time: `dealora setup --set goal.per_week=5`. Then restart her: `dealora restart`.

Without a terminal, or with `--yes`, nothing is asked (scripts, CI): `dealora setup --yes --set
company.name=… --set company.sells=… --set company.customers=… --set company.region=…`, or `--answers
company.json`.

### What gets rendered

| File in the profile | From |
|---|---|
| `SOUL.md` | `employee/SOUL.md`: her job description |
| `employee/skills/<skill>/SKILL.md` | `employee/skills/`: the nine skills |
| `desk/knowledge/company.md` | `employee/knowledge/company.md`: the company notes she works from |

Templates use `{{dotted.keys}}`. A key nobody defines stops the render, so a typo never reaches her
prompt. If you or she edit a rendered file, the next `dealora setup` keeps your version and puts the new
one in `employee/pending/` (`dealora setup --force` replaces it after a backup in `employee/backup/`).
`dealora doctor` lists the files that changed.

### Region packs

What only works in one market (its trade directories, company registry, job boards) is in a region pack,
`employee/regions/<name>/`. Its `region.json` lists names to match (`match`) and defaults for the time zone and
email language. An optional `not` list excludes lookalikes from matching and time zone suggestions. For example,
`London, ON` and `London (ON)` both refer to Ontario. A separate mention of the UK still counts.
Each `.md` file fills the slot of the same name in the skills. There are packs for Hong Kong and the United
Kingdom. A region without a pack works the same, without those shortcuts.

### Presets

A preset, `employee/presets/<name>/`, is one company's answers (`company.json`) plus its own copy of any
part of the employee (SOUL.md, a skill folder, the knowledge folder), which replaces the rendered part
whole. `dealora setup --preset dealora` makes Dora, Dealora's own sales employee.

## Her model

She thinks with one model, from a provider you have an account with. `dealora setup` asks for it the
first time, and `dealora model` changes it whenever you like (then `dealora restart`). It asks for:

1. the provider: DeepSeek, Qwen (通义千问), Kimi, GLM (智谱), MiniMax, OpenAI, Anthropic, Gemini,
   OpenRouter, or any other OpenAI-compatible API (Doubao, SiliconFlow, a local Ollama, …) by its address;
2. its API key, not shown as you type, which is checked with the provider;
3. the model, offered from the ones your account has;
4. then it makes one short call to that model;
5. and shows the price the daily cap counts it at (below).

The key goes into the profile's `.env` under the provider's own variable (`DEEPSEEK_API_KEY`,
`DASHSCOPE_API_KEY`, …, or `HERMES_MODEL_API_KEY` for another API), and the agent runtime keeps those
variables out of her terminal. The provider and the model go into the runtime's own settings
(`model.provider`, `model.default`, and `model.base_url` where the address is not the provider's usual one).

`dealora doctor` makes one short call to her model and says what is wrong in plain words: a refused key, a
model your account does not have, an account with no balance left.

Without questions (scripts, Docker): before the first `dealora setup`, set `DEALORA_MODEL_PROVIDER` (one of
`deepseek`, `qwen`, `qwen-cn`, `kimi`, `kimi-cn`, `glm`, `glm-intl`, `minimax`, `minimax-cn`, `openai`,
`anthropic`, `gemini`, `openrouter`, `custom`), optionally `DEALORA_MODEL`, and that provider's key variable
(listed in `.env.example`); for `custom`, also `DEALORA_MODEL_BASE_URL`. Setup uses them only while she has
no model that works. To change it later the same way: `dealora model --provider NAME [--model NAME]`, with
the key in the environment.

### What she spends

The runtime records the tokens of every call to her model: her own turns, her sub-agents, and its own
background work (such as condensing her long conversation). The plugin prices them model by model and adds
up the day, in your currency. Change a setting with, for example:

```bash
dealora hermes -p dora config set plugins.entries.dealora.settings.daily_cap 20
dealora restart
```

| Setting | Default | What it does |
|---|---|---|
| `currency` | by your language: 简体 CNY, 繁體 HKD, English USD | the currency of the cap and of every amount she reports |
| `daily_cap` | 10 (CNY, HKD) or 1.5 (USD) | the day's cap. At the cap only buyer replies, your messages and the daily review get through; new work waits for midnight. `0`: no cap on money |
| `daily_cap_tokens` | `0` (none) | a cap on tokens, for a model with no known price: new input, output and cache writes count, cache hits do not |
| `model_price` | none | a price you gave for one model in `dealora model`, per million tokens |

Prices come from the runtime's copy of the [models.dev](https://models.dev) catalogue, and otherwise from
the public prices of the suggested models as of December 2026. A price you type in `dealora model` wins
for that model. A model with no known price (a local model, an unusual endpoint) cannot be held by money:
`dealora model` asks for a cap on tokens instead (5 million a day unless you choose), and she tells you
once if such a model runs without one.

The amount is an estimate. Yuan and Hong Kong dollars use fixed rates (7.2 and 7.8 to the US dollar), and
prices that change with the time of day (DeepSeek's, for one) are counted at their usual rate, so your
provider's bill can differ.

## Her mailbox

She writes from your own mailbox, in your name, and reads the replies in it. `dealora setup` asks for it
right after her model, and `dealora mail` binds it again or binds another. It works out which service runs
the mailbox, says how to get the password that service gives mail programs (an app password, or an
authorisation code such as QQ Mail's 授权码), and checks it: it signs in, sends a test email to the mailbox
itself and finds it there. The password goes into the profile's `.env` as `EMAIL_PASSWORD`, which the
runtime keeps out of her terminal; the address and the servers go into the settings below (`mail_*`).

## Your phone: Telegram

Without it, what needs you waits in the workbench. With it, she messages you on Telegram when something
needs your decision (one button per option: a tap is your answer), when a buyer is interested, and with
the daily and weekly report; and you can write to her there. What you write reaches her one conversation,
the same one the workbench shows, and her answer comes back to Telegram.

`dealora telegram` connects it. It says how to make a bot with @BotFather (free, a minute), asks for the
bot's token and checks it, then waits for you to press Start in a chat with the bot: that is how it
learns who you are. Only you can then write to her; Telegram messages from anyone else are dropped.
It saves the token as `TELEGRAM_BOT_TOKEN` and your Telegram id as `TELEGRAM_ALLOWED_USERS` in the
profile's `.env` (the agent runtime's own Telegram adapter reads both), and the chat as `telegram_chat`
in her settings. Restart her afterwards (`dealora restart`). `dealora telegram --check` asks Telegram
whether the bot can still reach you; `dealora telegram --remove` disconnects it.

In the chat with her:

| You send | What happens |
|---|---|
| any text | it reaches her as your words; her answer comes back here |
| a tap on a decision's option | your answer to that decision, as the workbench's decision card sends it |
| `/status` | what she is doing, what is queued, what waits for you, today's spending |
| `/today` | today's companies, emails, replies and meetings |
| `/decisions` | each open decision again, with its buttons |
| `/pause` | she finishes what she is doing, then sends nothing and starts nothing new; she still answers you |
| `/resume` | she carries on (also `dealora resume` in a terminal) |
| `/help` | this list |

The runtime's own commands (`/new`, `/model`, `/stop`…) are refused there: you have one Dora with one
conversation. Photos and voice messages are not read; write instead.

Where Telegram is blocked, she needs a proxy for it: run `TELEGRAM_PROXY=http://host:port dealora telegram`.
The proxy is saved as `TELEGRAM_PROXY` in the profile's `.env` and used by her and by the runtime alike.

## Your phone: WhatsApp

Instead of Telegram, or as well. She writes to you from a spare number, linked to her the way WhatsApp
Web links a computer; you write to her from your own WhatsApp. She sends you the same things as on
Telegram, and a decision lists its options as 1, 2, 3: a reply with the number is your answer.

She uses the agent runtime's own WhatsApp bridge (the open-source Baileys library). It is not
WhatsApp's official interface, and it breaks WhatsApp's terms: WhatsApp may ban the number. So use a
spare number (WhatsApp or WhatsApp Business on a second SIM), never your own. Telegram, with its
official bots, is the safer choice.

`dealora whatsapp` connects it, on a terminal:

1. It says the above, then asks for the WhatsApp number you use every day (not the spare phone's), with
   + and the country code. She listens to that number only, and sends only to it. If the phone that
   scans turns out to have that same number, nothing is saved.
2. It installs what the bridge needs, with the runtime's own Node.js and npm: a few minutes the first
   time. On a slow connection, point npm at a nearer mirror:
   `NPM_CONFIG_REGISTRY=https://registry.npmmirror.com dealora whatsapp`.
3. It shows a QR code. On the spare phone, open WhatsApp → Settings → Linked devices → Link a device,
   and scan it. WhatsApp often answers the first scan by asking for a new code: the phone says it
   couldn't link, and a new code appears under the first. Scan that one. The link is listed on the
   phone as "Hermes Agent".

The QR code comes from Dealora's own pairing step ([`whatsapp_pair.mjs`](../employee/whatsapp_pair.mjs)),
on the Baileys the bridge installed, not from the bridge's pairing: the runtime pins Baileys 7.0.0-rc13,
which never shows that new code, so every scan fails. Once the runtime moves to Baileys 7.2.0 or later,
the step leaves the new code to Baileys.

It saves, in the profile's `.env`: `WHATSAPP_ENABLED=true`, `WHATSAPP_MODE=bot`, your number as
`WHATSAPP_ALLOWED_USERS`, `WHATSAPP_DM_POLICY=allowlist` and `WHATSAPP_GROUP_POLICY=disabled`, so
strangers and groups never reach her. Your number also goes into her settings as `whatsapp_chat`. The
link's keys stay where the runtime keeps them, in the profile's `platforms/whatsapp/session` folder,
readable by you only, and her bridge gets a port of its own (below). Restart her afterwards (`dealora restart`); a few minutes after she starts, she
greets you on WhatsApp.

To link another number, stop her first (`dealora stop`), because her running bridge has the link's keys
open; then run `dealora whatsapp` again and choose to link again. A failed try keeps the link she has.
`dealora whatsapp --remove`, also with her stopped, disconnects it; log out "Hermes Agent" on the spare
phone as well. `dealora whatsapp --check` looks at what is saved, but cannot tell whether WhatsApp still
accepts the link: `dealora logs` shows that.

If WhatsApp asks the spare number for a passkey while linking, a local Chrome or Edge can answer it:
`dealora whatsapp --passkey-browser "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`.

In the chat with her:

| You send | What happens |
|---|---|
| any text | it reaches her as your words; her answer comes back here |
| a number (`1`, `2`…) | your answer to her last decision, if nothing else from her came after it (her replies to your commands don't count); otherwise it is just words |
| a reply to one of her decisions | a number answers that decision; other words reach her as being about it |
| `/status`, `/today`, `/decisions`, `/pause`, `/resume`, `/help` | as on Telegram; `/decisions` sends each open decision again, with its numbers |

As on Telegram, the runtime's own commands are refused, and photos and voice messages are not read.

## Her settings

Her other settings are Hermes config keys under `plugins.entries.dealora.settings`, changed the same way.
Setup writes a default only when a key is not set, so your changes survive re-running it.

| Setting | Default | What it does |
|---|---|---|
| `daily_first_emails` | `30` | first emails a day; follow-ups and replies are not counted |
| `follow_up_workdays` | `3` | an unanswered email is chased after this many working days |
| `send_window` | `business_hours` | emails go out Monday to Friday, 9:00 to 18:00 on her clock; `always`: at any time |
| `review_time` | `18:00` | when the daily review is due (also changeable in the workbench) |
| `idle_minutes` | `60` | after this long with nothing to do she is woken to look for work |
| `low_water` | `5` | fewer companies ready for a first email than this: she goes to find more |
| `max_workers` | `3` | sub-agents running at once |
| `worker_overdue_minutes` | `45` | a sub-agent running longer than this is reported to her |
| `language` | from setup | your language (the workbench's language switch wins) |
| `owner_name`, `owner_title`, `signature` | from setup | whose name she writes in, and the signature under every email |
| `mail_address`, `mail_imap_host`, `mail_smtp_host`, … | from `dealora mail` | her mailbox and its servers |
| `mail_poll_seconds` | `90` | how often she reads the mailbox |
| `telegram_chat`, `telegram_since` | from `dealora telegram` | your chat with her bot, and since when (nothing older is pushed) |
| `whatsapp_chat`, `whatsapp_since` | from `dealora whatsapp` | your own WhatsApp number, and since when (nothing older is pushed) |

## Ports

| Variable | Default | |
|---|---|---|
| `WEBAPP_PORT` | 9120, or 9130 next to another Hermes installation | the workbench |

Set it before the first `install.sh` or `dealora setup`; later runs keep what was set.

Her WhatsApp bridge listens on 127.0.0.1, on a port `dealora whatsapp` picks once: the first free one
from 3001 that no other profile's bridge uses. It is saved as `platforms.whatsapp.extra.bridge_port`.
