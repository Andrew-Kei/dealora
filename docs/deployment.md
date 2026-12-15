# Deployment

Dealora runs on your computer (macOS, Linux or Windows) or in Docker. Each runs the same employee; they
differ in where she lives.

## On your computer (macOS or Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/Leonxu6/dealora/main/install.sh | bash
```

It installs everything under `~/.dealora`:

| Path | What |
|---|---|
| `~/.dealora/dealora` | this repository, at the latest release |
| `~/.dealora/hermes` | the agent runtime (Hermes Agent, the version in `workbench/HERMES_REF`) and its data: profiles, sessions, logs |
| `~/.dealora/hermes/profiles/dora` | your employee: company profile, job description, skills, notes, records |
| `~/.local/bin/dealora` | the `dealora` command |

An existing `~/.hermes` and its `hermes` command are not touched. Next to one, Dealora takes port 9130
instead of 9120.

The installer asks your language first and lists its stages; each stage shows as one line with a timer,
its output goes to `~/.dealora/install.log`, and a stage that fails shows its last lines. It then asks its
questions (the setup wizard, see [configuration](configuration.md)), starts her and opens her workbench. Later, `dealora start` and `dealora stop` start and stop her; while she
runs, the gateway restarts itself if it exits. On a Mac the computer is kept awake while she runs; a
closed lid still sleeps.

To have her start by herself when you log in, answer yes to the wizard's last question, or run
`dealora service install`: a launchd agent on macOS, a systemd user service on Linux (where it also tries
`loginctl enable-linger`, so she starts at boot, before anyone logs in). `dealora start` and `dealora
stop` then go through the service, and `dealora service remove` undoes it. The service keeps the PATH,
proxy and language settings of the shell that installed it: after changing those, run `dealora service
install` again.

Install options: `--version v0.2.1`, `--no-start`, `--build-workbench` (build the workbench from source:
needs Node.js 26 and pnpm), and the setup options (`--yes --set company.name=…`, `--no-model`,
`--no-mail`, `--no-phone`).

From a clone instead of curl:

```bash
git clone https://github.com/Leonxu6/dealora && cd dealora && ./install.sh
```

The clone is used where it is. Its workbench is downloaded when it is a release's (nothing under
`workbench/` changed since the release tag) and built from source otherwise.

### Into an existing Hermes installation

If you already run Hermes Agent at the version in `workbench/HERMES_REF`:

```bash
git clone https://github.com/Leonxu6/dealora && cd dealora
workbench/scripts/get.sh                      # the workbench
bin/dealora --hermes-home ~/.hermes setup
bin/dealora --hermes-home ~/.hermes start
```

Her profile is `~/.hermes/profiles/dora` (`--profile` for another name). Outside her profile, setup
changes the host config in two places: the webapp turned on (`webapp.enabled`), and, only if it is not
set, `kanban.dispatch_profiles` limited to the host profile so the shared task board never starts workers
for her. (Setup for v0.1 also added a webhook route for the simulated buyers' replies; setup for v0.2
removes it, and turns the host's webhook listener off if nothing else uses it.)

## On Windows

In PowerShell, on 64-bit Windows 10 or later, with no administrator rights:

```powershell
irm https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1 | iex
```

(From the Command Prompt: `powershell -ExecutionPolicy Bypass -c "irm
https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1 | iex"`.) It installs everything under
`%USERPROFILE%\.dealora`:

| Path | What |
|---|---|
| `.dealora\dealora` | this repository, at the latest release |
| `.dealora\hermes` | the agent runtime (Hermes Agent, by its own Windows installer, with its own Python, Git and Node.js) and its data |
| `.dealora\hermes\profiles\dora` | your employee |
| `.dealora\bin\dealora.cmd` | the `dealora` command, on your user PATH |

The runtime's installer puts its own folder on your PATH; the Dealora installer puts the PATH back as it
was, so an existing `hermes` command stays the one that answers (this runtime's is `dealora hermes`). Next to
an existing Hermes installation (`%LOCALAPPDATA%\hermes` or `~\.hermes`), Dealora takes port 9130.

The rest is as on a Mac: the language first, one line per stage (details in `.dealora\install.log`), the
setup wizard, then she starts and her workbench opens in your browser. She runs in the background without a
window (`employee/scripts/run_gateway.py` on the runtime's `pythonw.exe`), the gateway restarts if it exits,
and the computer is kept awake while she runs. The computer's proxy (Settings > Network & internet > Proxy)
is passed on to her and to the installer's downloads. `dealora` works the same in PowerShell and in the
Command Prompt.

`dealora service install` adds her to your startup apps (a value under
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`): she starts when you log in. `dealora service
remove` undoes it.

Install options: `-Version v0.2.1`, `-NoStart`, and the setup options (`-Yes -Set company.name=…`,
`-NoModel`, `-NoMail`, `-NoPhone`). Pass them to the one-liner like this:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1))) -NoStart
``` `DEALORA_ARCHIVE` installs from a Dealora .zip you already have (from a mirror, or offline)
instead of downloading it.

From a clone, run `.\install.ps1` in it: the clone is used where it is. Windows does not build the workbench
from source: a clone between releases needs a bundle built on macOS or Linux (`workbench/scripts/build.sh`),
passed in `DEALORA_WORKBENCH_TARBALL`.

Tested on Windows in CI: the installer in Windows PowerShell 5.1 from start to uninstall, an update over it,
and the tests. Not yet tried on Windows: WhatsApp.

## Docker (servers)

```bash
git clone https://github.com/Leonxu6/dealora && cd dealora
cp .env.example .env              # fill in DEALORA_PASSWORD
docker compose run --rm setup     # the setup wizard: her model, your mailbox, your company (in the terminal)
docker compose up -d dealora
```

The image is the official `nousresearch/hermes-agent` image of the pinned version with this repository
in `/opt/dealora`. Her data lives in the `dealora-data` volume. The workbench is on
`http://localhost:9120`, behind a sign-in page: user `boss`, the password from `.env`.

The `dealora` command works in the container too; run it as the image's user so her files stay hers:
`docker compose exec -u hermes dealora /opt/dealora/bin/dealora status`. After changing her company
profile (`docker compose run --rm setup --again`), restart her: `docker compose restart dealora`.

To connect your phone later, or change it, stop her and use the setup container, which has a terminal
(the WhatsApp QR code shows there):

```bash
docker compose stop dealora
docker compose run --rm --entrypoint /opt/dealora/bin/dealora setup whatsapp    # or: telegram
docker compose up -d dealora
```

WhatsApp in Docker has not been tried yet in this release.

To serve it on a domain, put it behind a reverse proxy with HTTPS and set `DEALORA_PUBLIC_URL` to the
address the browser opens. Docker support is new in this release and tested by CI only on Linux.

## Updating

Run the installer again (from a clone: `git pull && ./install.sh`):

```bash
curl -fsSL https://raw.githubusercontent.com/Leonxu6/dealora/main/install.sh | bash
```

On Windows, the PowerShell command again (`irm https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1
| iex`); if she is at work, she stops for the update and starts again after it.

It moves to the latest release (`--version` for another), and the agent runtime and the workbench with
it, then restarts her. Her company profile, your settings and any file you or she edited are kept; a
new version of an edited file waits in `employee/pending/`.

From v0.1, stop her first (`dealora stop`; with Docker, `docker compose stop dealora`), then update.
v0.1 worked a simulated market, and v0.2 writes from your real mailbox, so setup moves her v0.1 records
(prospects, emails, agenda, notes) to `archive/practice-market-<date>` in her profile and she starts
afresh; then the wizard asks for what v0.1 did not need: your mailbox, and your name for her emails.

Do not run `hermes update` on `~/.dealora/hermes`: Dealora is tested against the pinned runtime, and
each Dealora release moves the pin.

## Removing

```bash
dealora uninstall
```

It stops her and deletes `~/.dealora` (on Windows `%USERPROFILE%\.dealora`, in the background over a minute
or two once the command has ended, and the `dealora` command leaves your PATH): her records and notes go with
it. Back up `~/.dealora/hermes/profiles/dora` first if you want to keep them.
