# GPU Dashboard for NVIDIA

A free, open-source Linux app that shows how your NVIDIA graphics card is doing and keeps
its driver up to date. It's a bit like the NVIDIA app on Windows, but for Linux, and you
never need the terminal.

![Overview](docs/overview-light.png)

> Not affiliated with or endorsed by NVIDIA Corporation. "NVIDIA" and "GeForce" are
> trademarks of NVIDIA Corporation, used here only to say which hardware the app supports.

## ➜ [How to install](INSTALL.md)

Download, unpack, double-click `install.sh`. Full step-by-step guide: **[INSTALL.md](INSTALL.md)**.

## What you get

**Overview** – live tiles with 3-minute history graphs (hover for exact values):
temperature with a Normal / Warm / Hot / Throttling indicator based on your card's own
slow-down limit, GPU load, video memory, power draw, graphics clock and fan. A plain-English
line tells you if anything is holding the GPU back (heat, power limit, idle).

**Details** – everything the driver reports: VBIOS, compute capability, PCIe link,
temperature limits, memory, all clocks, power limits, video encoder/decoder load, CUDA
version, hybrid-graphics mode. **Copy full report** puts it all on the clipboard for
forum posts.

**Programs** – which programs are using the NVIDIA GPU and how much video memory each takes.

**Driver** – checks for a newer driver when the app starts and updates it with one click
(your desktop's normal password window, progress shown, restart offered at the end).

**App updates** – the app checks GitHub for new versions of itself and installs them
in place. No password needed, and the download is checksum-verified before anything
changes.

Works in light and dark themes and follows your desktop's look.

![Driver page](docs/driver-dark.png)

## Where downloads come from

GPU Dashboard downloads two kinds of things. Both come only from these places:

| What | Where it comes from | How it's checked |
|---|---|---|
| **The app itself** and its updates | This repository's GitHub releases only: <https://github.com/JannieLombardSA/gpu-dashboard/releases> | Each release ships a `SHA256SUMS` file. The app refuses an update whose checksum doesn't match, and changes nothing. |
| **NVIDIA drivers** | Made by NVIDIA, packaged and signed by your Linux distribution, and downloaded from your distribution's own official repositories with its own package manager (see the table below). Never nvidia.com's `.run` installer or a random website. | Your package manager's normal signature checks (apt, dnf or pacman). |

The app shows the real sources on screen, looked up on your own computer rather than
just described:

- **Driver page** shows who made the driver (NVIDIA), who packaged and signed it
  (e.g. Ubuntu (Canonical), Debian, RPM Fusion, Arch Linux), the exact server it will be
  downloaded from (e.g. `http://za.archive.ubuntu.com/ubuntu  (resolute-updates/restricted)`),
  the package name, and a **Source check** line.
- **The Source check warns you** if the driver would come from somewhere other than your
  distribution's official archive. Examples are a third-party PPA you added, or a server
  that isn't one of the archive's own addresses.
- **"Update the NVIDIA driver?"** repeats all of this before anything is downloaded.
- **The update log** (Show details) shows every file as it's downloaded, with its full address.
- **Settings & about** shows the exact GitHub address app updates come from, and the
  "Update GPU Dashboard?" question shows the exact download link.

Releases are built automatically by the GitHub workflow in
[`.github/workflows/release.yml`](.github/workflows/release.yml) from the code you can see
in this repository, so anyone can check what went into them.

## Supported distributions

| Distribution | How the driver is updated (and where it's downloaded from) | Notes |
|---|---|---|
| Ubuntu, Kubuntu, Mint, Pop!_OS, Zorin… | `ubuntu-drivers install`, from the official Ubuntu archive | Installs the driver Ubuntu recommends for your card. Ubuntu's drivers are pre-signed, so they work with Secure Boot on. |
| Debian | `apt-get install --only-upgrade nvidia-driver`, from Debian's official non-free repository | Upgrades the driver you already have (needs `non-free`). |
| Fedora | `dnf upgrade akmod-nvidia…` then `akmods --force`, from RPM Fusion (rpmfusion.org) | Waits for the kernel module to build before saying it's safe to restart. With Secure Boot on you need the akmods key enrolled ([RPM Fusion guide](https://rpmfusion.org/Howto/Secure%20Boot)). |
| Arch, EndeavourOS, Manjaro | `pacman -Syu`, from your distribution's official repositories | Arch only supports full upgrades, so this updates everything. |
| Others | – | Monitoring works; driver updates are left to your system. Pull requests welcome. |

Drivers always come from your distribution's own repositories, never NVIDIA's `.run`
installer. Mixing the two is a common way to break a system.

## Privacy

The app reads your hardware locally. The only network request is the optional start-up
check for a new app version (to api.github.com). It sends nothing about you or your
computer. Switch it off under **Settings & about**.

## How the code is organised (MVVM)

```
gpu_dashboard/
├── models/                  plain Python, no Qt – unit-tested
│   ├── system.py              commands, /etc/os-release, Secure Boot, hybrid mode
│   ├── gpu.py                 NVIDIA cards: lspci, nvidia-smi (fields auto-detected), /sys
│   ├── driver_backends.py     one class per distro: how to check and update the driver
│   └── app_update.py          GitHub releases: check, download, verify, swap in
├── services/
│   ├── process_runner.py      long commands in the background (QProcess)
│   └── settings.py            remembers choices (QSettings)
├── viewmodels/
│   ├── dashboard_viewmodel.py tiles, history, details, programs → display-ready text
│   ├── driver_viewmodel.py    driver state and the update flow
│   ├── app_update_viewmodel.py
│   └── jobs.py                runs slow work off the UI thread
├── views/                   widgets only: show ViewModel state, forward clicks
│   ├── main_window.py, pages.py, widgets.py (graph, tiles), theme.py
└── __main__.py              builds Models → ViewModels → View
```

Views never touch hardware or run commands. ViewModels never touch widgets.
**Adding a distro** = one `DriverBackend` subclass in `driver_backends.py`, added to `BACKENDS`.

`nvidia-smi` supports different fields on different driver versions, and asking for an
unknown one fails the whole query. So the app first asks `nvidia-smi --help-query-gpu`
what's supported and requests only those fields.

## Development

```sh
python3 -m unittest          # tests (no GPU or Qt needed)
python3 -m gpu_dashboard     # run from the source folder
```

### Publishing a new version

1. Change `__version__` in `gpu_dashboard/__init__.py`.
2. Commit and push to `main`.

The GitHub workflow runs the tests, builds `gpu-dashboard-<version>.tar.gz` and
`SHA256SUMS`, and publishes the release. Installed copies offer the update the next
time they start.

## Licence

GPL-3.0-or-later (see [LICENSE](LICENSE)). PyQt6 is GPL-licensed, so the app is too.
