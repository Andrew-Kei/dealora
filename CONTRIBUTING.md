# Contributing

Thank you for helping. Issues, ideas and pull requests are all welcome.

## Where things are

| Folder | What |
|---|---|
| `plugin/dealora/` | The runtime plugin: event queue and scheduler, tools, hooks, guardrails, the owner's mailbox (`mail/`, `mailer.py`), the boss's phone (`phone.py`, `telegram*.py`, `whatsapp.py`), model prices and the daily cap (`llm/`, `spend.py`), workbench RPC |
| `employee/` | Her job description, skills, company-notes template, region packs, presets; the setup wizard (`wizard.py`) and its parts (`modelbind.py`, `mailbind.py`, `telegrambind.py`, `whatsappbind.py`, `service.py`), `onboard.py`, `setup.sh`, and `brand.sh`, the terminal's look (copied into `install.sh`) |
| `workbench/` | The boss's web app, as an overlay on the upstream desktop app (see [workbench/README.md](workbench/README.md)) |
| `bin/dealora`, `install.sh`, `deploy/` | Installing and running; on Windows `install.ps1` and `employee/dealora_win.py` (the `dealora` command), with `winsys.py`, `brand.py` and `setup_profile.py` |
| `docs/` | Architecture, configuration, deployment; `design-notes/` are the original design documents (Chinese) |

## Running the tests

```bash
# plugin (Python 3.11+)
cd plugin && uv run --no-project --with pytest --with pyyaml python -m pytest -q dealora/tests && cd ..
# setup and onboarding (Python 3.9+)
uv run --no-project --with pytest python -m pytest -q employee/tests
# on Windows, add --with tzdata to both (Windows has no time zone database of its own)
# the workbench: build from the pinned upstream source, type-check, run its tests (Node.js 26)
workbench/scripts/build.sh --test
```

CI runs all of these, shellcheck, a secret scan of every commit (gitleaks, with `.gitleaks.toml`), an
`install.sh` run on Linux and macOS, the Python suites and an `install.ps1` run (install, start, the startup
entry, an update, uninstall) on Windows, and the Docker image.

## Trying her out without writing to real companies

She sends real email from the mailbox you bind. While you develop, bind a test mailbox, and limit who her
emails may go to: with `mail_allowlist` set, an email to anyone else is refused before it is sent, and she
is told why. An entry is an address or a domain (`@example.com`).

```bash
dealora hermes -p dora config set plugins.entries.dealora.settings.mail_allowlist '["you@example.com", "@example.org"]'
dealora restart
```

Unset it (`dealora hermes -p dora config unset plugins.entries.dealora.settings.mail_allowlist`) before she
writes to real companies.

## Pull requests

- One change per pull request, with a test when it changes behaviour.
- Keep what she reads (her job description and skills) and what the boss sees in plain words: no internal
  ids, tool names or file paths in either.
- Changes to the workbench are made in a full checkout of the upstream app and brought back with
  `workbench/scripts/sync-from-fork.sh`; see [workbench/README.md](workbench/README.md).

By contributing you agree that your contribution is licensed under the Apache License 2.0.
