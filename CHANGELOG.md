# Changelog

## v0.2.1 (2026-12)

One command installs her on Windows too, and on a Mac fresh out of the box.

- **Windows.** In PowerShell: `irm https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1 | iex`,
  with no administrator rights. It installs the agent runtime with its own Windows installer, her workbench
  and the `dealora` command, asks the same questions in the same three languages, and starts her. She runs in
  the background without a window, `dealora service install` has her start when you log in, and `dealora
  uninstall` takes it all away. Every `dealora` command works in PowerShell and in the Command Prompt. Her
  clock follows the time zone Windows is set to, and the computer's proxy is passed on to her. Not yet tried
  on Windows: WhatsApp.
- **A new Mac.** Without Apple's command line tools, git is only a stand-in, and the installer failed at its
  first download with a network error. It now asks macOS for the tools, says in your language to click
  Install, and carries on once they are in.
- **From a .zip** (Windows): `DEALORA_ARCHIVE` installs Dealora from a copy you already have, from a mirror
  or offline.

## v0.2.0 (2026-12)

She works for real: she writes from your own mailbox, in your name, and reaches you on your phone. The
simulated market is gone.

- **Your mailbox.** `dealora mail` binds the mailbox you already have, over SMTP and IMAP: Gmail and
  Google Workspace, QQ Mail, 163, 126, Tencent and Alibaba business mail, iCloud, Yahoo, or your own mail
  server, found from the address (and its MX records). It says how to get the password that service gives
  mail programs and checks it end to end: it signs in, sends the mailbox a test email and finds it there.
  Microsoft mailboxes are recognised and refused, with the reason: they no longer accept a password.
- **Emails as yours.** Plain text, from your address, with your name, title and signature, and no mention of
  her; threaded with Message-ID, In-Reply-To and References. They go out Monday to Friday, 9:00 to 18:00 on
  her clock, at most 30 first emails a day (follow-ups and replies are not counted), and an unanswered email
  is chased after three working days. A send that fails is recorded with its reason and never counted as
  sent; a refused password stops all mail and tells you once. For testing, `mail_allowlist` limits who her
  emails may go to (see CONTRIBUTING.md).
- **Replies read from your mailbox,** every 90 seconds, without marking anything read: replies to her
  emails and mail from the companies she has written to become events for her; other mail is passed over. A
  bounce sends the company back to "find a contact"; when you answer a prospect yourself (she reads your
  Sent folder), she does not answer again.
- **Your phone.** `dealora telegram` connects a bot of yours and pairs it with your account; `dealora
  whatsapp` links a spare number by its QR code, with a pairing step of Dealora's own, to the runtime's
  WhatsApp bridge (not WhatsApp's official interface: the number can be banned, so never use your own),
  and asks for the number you use every day: she listens to that one only. Decisions arrive with a button
  (or a number) per option, and when an option is too long for its button, every option is listed in full
  and numbered; notices when a buyer is interested or something breaks; the daily and weekly report. What
  you write there joins her one conversation; `/status`, `/today`, `/decisions`, `/pause`, `/resume`
  answer at once.
- **Any model.** DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenAI, Anthropic, Gemini, OpenRouter, or any other
  OpenAI-compatible API, chosen with `dealora model`, which checks the key and the model with one call.
- **Spending, counted by the plugin.** Every model call is priced model by model, from the runtime's copy of
  the models.dev prices (or a price you give), the runtime's own background calls included. The cap is in
  yuan, Hong Kong dollars or US dollars; a model with no known price gets a cap on tokens instead.
- **A setup wizard,** in 繁體中文, 简体中文 or English: language, model, mailbox, company, you, what she says
  about price, how much she does a day, your phone, starting at login. Each step is checked on the spot and
  saved as it is answered. One part at a time: `dealora model`, `dealora mail`, `dealora telegram`,
  `dealora whatsapp`. Also new: `dealora pause` and `resume`, `dealora restart`, `dealora service install`
  (launchd on macOS, systemd on Linux), and a `dealora doctor` that checks her model, the mailbox and your
  phone. After the wizard, what setup and the everyday commands print follows your language; `doctor` and
  `logs` stay in English.
- **The installer and the `dealora` command, redone.** The installer opens with Dora and the name, asks your
  language before anything else, lists its five stages and the two things to have ready (a model's API key, a
  mailbox and its app password), then shows each stage as one line with a timer; the full output goes to
  `~/.dealora/install.log`, and a stage that fails shows its last lines. The wizard lists its steps first, shows
  a progress bar and one line on what each step is for, and ends with a card of what was set up. `dealora` on
  its own opens a menu (start or open her, her day, your phone, her model, the mailbox, setup again); `dealora
  help` lists the commands in your language.
- **The workbench.** Emails with their headers, copies and attachment names, the ones that did not go out
  and the ones you wrote yourself; today's spending in your currency; your phone messages shown as your
  words. Work her helpers hand back shows as one line, never as your words; the status line speaks your
  language while she condenses, waits or drafts; the changed-files card is gone; each event says when it
  reached her; her next steps keep their line breaks; today's numbers wrap in a narrow window; the browser
  tab counts what she said while you were away.
- **Line breaks** that a model escaped twice become real ones before anything is stored or sent.
- **A secret scan** with gitleaks over every commit, in CI.
- **Removed:** the simulated market (the buyer simulator, its webhook and its workbench button).
- **Upgrading from v0.1:** stop her first (`dealora stop`), then run the installer. Setup moves her v0.1
  records to `archive/practice-market-<date>` in her profile, and she starts afresh with real mail.
- Runs on Hermes Agent v0.23.5, unmodified, as before.

## v0.1.0 (2026-12)

The first public release: one AI sales employee, working a simulated market, set up for your company.

- **The employee.** A job description and nine skills rendered for your company from one interview
  (`dealora setup`), with a region pack for market-specific sources (Hong Kong) and a preset for
  Dealora's own Dora.
  Files you edit are kept on every re-run.
- **The plugin.** One lifelong main conversation fed by one prioritised event queue; agenda, work orders
  and decisions; a next step for every company being worked; one first email per company; guardrails on
  the database, the runtime and secrets; a daily spend cap; recovery after a crash; a self-check of the
  runtime it relies on, reported by `dealora doctor`.
- **The workbench.** A boss's desk in English, 简体中文 and 繁體中文: the conversation with her, her jobs in
  plain words, prospects, emails, decisions and her daily log.
- **The simulated market.** Hidden buyer personas, reply rates set high on purpose, replies that follow on
  from where the thread stands, delivered as signed webhooks on a real clock.
- **Install and run.** `install.sh` (macOS, Linux), the `dealora` command (setup, start, open, status,
  logs, doctor, stop, uninstall), Docker.
- Runs on Hermes Agent v0.23.5 and DeepSeek.
