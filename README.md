# Leadwood

**Graphics card and system monitor for Linux** (called *GPU Dashboard* until version 0.5.0).

A free, open-source Linux app that shows how your graphics card is doing and keeps its
driver up to date. It works with **NVIDIA, AMD and Intel** graphics and finds your cards by
itself, including laptops with two graphics chips. It also shows your **processor (CPU) and
memory (RAM)**, so one app covers the lot, and can show the figures you choose on your
panel. You never need the terminal.

![Overview](docs/overview-light.png)

> Not affiliated with or endorsed by NVIDIA, AMD or Intel. Their names are trademarks of
> their owners, used here only to say which hardware the app supports.

## ➜ [How to install](INSTALL.md)

Download, unpack, double-click `install.sh`. Full step-by-step guide: **[INSTALL.md](INSTALL.md)**.

## What you get

**Overview**: live tiles with 3-minute history graphs (hover for exact values) for
temperature (with a Normal / Warm / Hot / Critical word, not just a colour), GPU load,
video memory, power draw, graphics clock and fan. A tile the card can't report says why.
A plain-English line says if anything is holding the GPU back. Built-in Intel graphics,
which have no sensors of their own, show the processor's temperature (same chip) and how
much of the time they are awake. If the processor has built-in graphics that are
switched off in the BIOS or UEFI settings, the Overview says so and explains how to switch
them back on.

**Details**: everything the driver reports, grouped, with **Copy full report** for forum posts.

**Programs**: which programs use the graphics card and how much memory each takes (NVIDIA).

**CPU & RAM**: live tiles with history graphs for processor temperature (with the same
Normal / Warm / Hot / Critical word), load, clock speed and power draw, and for memory and
swap use; a bar per core; and the busiest programs by processor and by memory (a program's
processes are added together, so a web browser shows once). The Overview has a one-line
summary of it.

*Processor power draw* needs an administrator password, because Linux has kept the
processor's energy counter locked since 2020 (reading it very quickly can leak secrets, an
attack called Platypus). The app explains this before asking, then uses a tiny separate
reader that only reports the average every few seconds, far too slowly for that attack. It
asks your password once per session, or never again if you tick **Don't ask for my password
again**. That choice lets only your account start that one reader without a password;
nothing else is unlocked, and the counter itself stays locked. Change it or remove the
reader under **Settings and about**.

**Driver**: one section per driver your computer uses.

- *NVIDIA*: checks for a newer driver at start and updates it with one click.
- *AMD and Intel*: the driver is built into Linux itself (the kernel) and the graphics
  libraries come from **Mesa**. The app shows your Mesa and kernel versions and updates
  Mesa with one click, from your distribution's own repositories.

**Panel widget**: switch it on under **Settings and about** and choose which figures to
show: the graphics card's (temperature, load, memory, power, clock, fan, for the card you
choose) and the processor's and memory's (CPU temperature, CPU load, RAM), for example
`46 °C · 37 % · CPU 52 °C · RAM 7.2 GiB`.

- *KDE Plasma* (Kubuntu, CachyOS KDE): a small widget on your panel shows the figures as
  text, for example `46 °C · 37 %`. Click it to open the app.
- *Other desktops* (Linux Mint Cinnamon, GNOME, Xfce): an icon in the system tray; point
  at it to see the figures. It can start when you log in.

**Report a problem**: click **Report a problem** (bottom left, or Ctrl+Shift+R). Point at the
part of the app that isn't working (or choose it from a list), say what happened, and check
exactly what will be sent. Click **Send** and it goes straight to this project's
[GitHub issues](https://github.com/JannieLombardSA/leadwood/issues) as a public issue.
**You don't need a GitHub account** and nothing is sent before you click Send. Your user name
and home folder are removed from the report.

**Suggest a feature**: click **Suggest a feature** (bottom left, or under Settings and about).
Give the idea a name, say what it should do and, if you like, how it would help you, then
click **Send**. It becomes a public feature request on GitHub, again with no account needed.

How sending without an account works: the app passes the text to a small relay run by the
project owner (a Google Apps Script, [`relay/`](relay/README.md)), which creates the GitHub
issue. The relay accepts text only, at most 30 issues an hour, and the GitHub key it uses
can do nothing but manage this project's issues. If the relay can't be reached, the window
says so, keeps what you typed, and offers **Copy**.

**When something goes wrong**: if the app hits a fault in its own code, it doesn't close or
fail silently. A bar says what part was affected and offers **Report it**, with the error and
the exact file and line already attached.

**Logs**: everything the app does is written to daily log files in
`~/.local/state/leadwood/logs` (kept for two weeks), each line with the time, the part of the
app and the exact function and line. **Settings and about → Open log folder** opens them.

**What's new**: after an update the app shows a short note of what changed, once. It can be
read again under **Settings and about**.

**App updates**: the app checks GitHub for new versions of itself and installs them in
place. No password needed, and the download is checksum-verified first.

**Overclocking and fan curves** are deliberately left out. The app points you to
[LACT](https://github.com/ilya-zlobintsev/LACT), a free tool that does this well for
NVIDIA, AMD and Intel.

Works in light and dark themes and follows your desktop's look.

![Panel widget settings](docs/settings-light.png)

## Where downloads come from

| What | Where it comes from | How it's checked |
|---|---|---|
| **The app itself** and its updates | This repository's GitHub releases only: <https://github.com/JannieLombardSA/leadwood/releases> | Each release ships a `SHA256SUMS` file. The app refuses an update whose checksum doesn't match, and changes nothing. |
| **NVIDIA drivers** and **Mesa** (AMD and Intel) | Packaged and signed by your Linux distribution, downloaded from its own official repositories with its own package manager. Never nvidia.com's `.run` installer or a website. | Your package manager's normal signature checks (apt, dnf or pacman). |

The Driver page looks the sources up on your own computer and shows who made the driver,
who packaged and signed it, the exact server it comes from and a **Source check** that
warns you about anything unofficial (such as a PPA you added). The same details are
repeated before anything is downloaded, and the update log shows every file's address.

Releases are built by the GitHub workflow in
[`.github/workflows/release.yml`](.github/workflows/release.yml) from the code in this
repository, so anyone can check what went into them.

## Window sizes

The layout adapts to the window: from half a laptop screen (680 pixels wide) to a wide
monitor, tiles, cards and buttons rearrange into as many columns as fit, and nothing needs
sideways scrolling.

## Supported distributions

| Distribution | NVIDIA driver | Mesa (AMD and Intel) |
|---|---|---|
| Ubuntu, Kubuntu, **Linux Mint**, Pop!_OS, Zorin | `ubuntu-drivers install` (Ubuntu or Mint archive; pre-signed for Secure Boot) | `apt-get install --only-upgrade` of the installed Mesa packages |
| Debian, LMDE | `apt-get install --only-upgrade nvidia-driver` (needs `non-free`) | same as above |
| Fedora | `dnf upgrade akmod-nvidia…` then `akmods --force` (RPM Fusion) | `dnf upgrade mesa-*` |
| Arch, **CachyOS**, EndeavourOS, Manjaro | `pacman -Syu` (full upgrade, as Arch requires) | `pacman -Syu` |
| Others | Monitoring works; updates are left to your system. | same |

## Privacy

The app reads your hardware locally, as your own user. The only part that ever runs as
root is the optional processor power reader described above: it is installed, after your
password, as `/usr/local/libexec/jannielombardsa/power-reader` (root-owned, so nothing can
change it) with its permission in `/usr/share/polkit-1/actions/`, and, only if you chose
"don't ask again", a rule for your account in `/etc/polkit-1/rules.d/`. It reads one
counter and prints one number every few seconds. `uninstall.sh` removes it.

It only uses the network for two things:

- the optional start-up check for a new app version (to api.github.com), which sends
  nothing about you or your computer; switch it off under **Settings and about**;
- a problem report or suggestion, and only when you click **Send**. Exactly the text shown
  in the window goes to the project's relay on script.google.com, which posts it as a
  public GitHub issue. Google sees the connection as it does for any website; nothing else
  is kept.

## How the code is organised (MVVM)

```
leadwood/
├── models/                  plain Python, no Qt, unit-tested
│   ├── system.py              commands, /etc/os-release, Secure Boot, hybrid mode, Mesa version
│   ├── gpu.py, gpu_types.py   finds every card (lspci) and reads it
│   ├── vendors/               nvidia.py (nvidia-smi), amd.py and intel.py (/sys)
│   ├── driver_backends.py     one class per distro and driver: check, source, update
│   ├── cpu.py                 processor (/proc/stat, cpufreq, hwmon) and memory (/proc/meminfo)
│   ├── processes.py           the busiest programs (/proc/<pid>), added up per program
│   ├── cpu_power.py           where the root power reader lives and how to run it
│   ├── app_update.py          GitHub releases: check, download, verify, swap in
│   ├── problem_report.py      a problem report's text and GitHub address
│   ├── suggestion.py          a feature suggestion's text and GitHub address
│   ├── feedback.py            sends a report or suggestion through the relay
│   ├── language.py            available languages and the chosen one
│   ├── panel.py               panel choices, start-at-login, launch commands
│   └── plasma_widget.py       installs and adds the KDE Plasma widget
├── services/                words file, theme, settings, log, single instance, process runner
├── viewmodels/              display-ready state; no widgets
├── views/                   widgets only: show ViewModel state, forward clicks
├── resources/
│   ├── lang/en-GB.json        every word the app shows (one file per language; af-ZA.json)
│   ├── lang/whats-new.*.json  the short release notes shown after an update
│   ├── feedback/feedback.json the relay's address (empty: open GitHub in the browser)
│   ├── power/                 the root power reader, its one-time setup and polkit files
│   ├── report/areas.json      the parts of the app a problem can be reported on
│   ├── style/                 tokens.json + app.qss (every colour and size, one place)
│   └── plasmoid/              the KDE Plasma panel widget (QML)
├── panel_cli.py             prints one reading for the Plasma widget (no Qt, starts fast)
└── __main__.py              builds Models → ViewModels → View
relay/                       the feedback relay (Google Apps Script) and how to set it up
```

How the code meets the project's coding and interface standards is in
[docs/STANDARD.md](docs/STANDARD.md).

## Development

```sh
python3 -m unittest              # tests (no graphics card or display needed)
python3 tools/check_standard.py  # the coding-standard check (needs pycodestyle)
python3 -m leadwood         # run from the source folder
```

### Publishing a new version

1. Change `__version__` in `leadwood/__init__.py`, add a [CHANGELOG](CHANGELOG.md) entry, and
   add the version's short notes for people to `leadwood/resources/lang/whats-new.en-GB.json`
   (a test refuses a release without them).
2. Commit and push to `main`.

The workflow checks the standard, runs the tests, builds `leadwood-<version>.tar.gz`
and `SHA256SUMS`, and publishes the release. Installed copies offer the update next time
they start.

## Similar projects

- [LACT](https://github.com/ilya-zlobintsev/LACT): overclocking, fan curves and power
  limits for NVIDIA, AMD and Intel.
- [nvtop](https://github.com/Syllo/nvtop): a terminal monitor for many GPU makes.
- KDE's **System Monitor** and Mint's **Driver Manager** cover parts of this too. GPU
  Dashboard puts monitoring, driver updates and a panel widget in one place for all three makes.

## Licence

GPL-3.0-or-later (see [LICENSE](LICENSE)). PyQt6 is GPL-licensed, so the app is too.

## Languages

Leadwood is available in English and Afrikaans. Choose under
Settings and about → Language.

To add a language, copy `leadwood/resources/lang/en-GB.json` to a
file named after the language (for example `de-DE.json`), translate
every value (keep the `{name}` parts exactly as they are), set
`language.name`, `number.group` and `number.decimal`, and add a
`whats-new.de-DE.json` with the release notes. The tests check that the
new file has every key and placeholder.

## Why "Leadwood"?

The leadwood (*Combretum imberbe*, in Afrikaans *hardekool*) is one of the tallest and
toughest trees of the southern African bushveld. From high up in one you can see everything
around you, which is what this app tries to do for your computer.

Already have GPU Dashboard? Update it as usual from **Settings and about**: it moves itself
over to Leadwood, keeping your settings, language and panel widget.
