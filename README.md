# GPU Dashboard for NVIDIA

A small, free and open-source Linux app that shows the basics of your NVIDIA
graphics card and updates its driver with one click. No terminal needed.

![Screenshot](docs/screenshot.png)

> Not affiliated with or endorsed by NVIDIA Corporation. "NVIDIA" and "GeForce"
> are trademarks of NVIDIA Corporation and are used here only to say which
> hardware the app works with.

## What it does

- Lists every NVIDIA card in the computer: model, driver in use, driver version,
  video memory, temperature, load, power draw, clocks, performance state and VBIOS.
- **Check for updates** compares your installed driver with what your distribution offers.
- **Update driver** installs it through your distribution's own package manager.
  Your desktop's normal password dialog appears (pkexec), progress shows in the
  window, and it offers to restart when finished.
- Live figures can be switched off. On laptops with hybrid graphics, reading
  them keeps the NVIDIA chip awake and uses battery.

It only ever installs drivers from your distribution's repositories, never the
`.run` installer from nvidia.com. Mixing the two is a common way to break a system.

## Supported distributions

| Distribution | How the driver is updated | Notes |
|---|---|---|
| Ubuntu, Kubuntu, Mint, Pop!_OS, Zorin… | `ubuntu-drivers install` | Installs the driver Ubuntu recommends for your card. Ubuntu's drivers are pre-signed, so they work with Secure Boot on. |
| Debian | `apt-get install --only-upgrade nvidia-driver` | Upgrades the driver you already have (needs `non-free` enabled). |
| Fedora | RPM Fusion: `dnf upgrade akmod-nvidia…` then `akmods --force` | Waits for the kernel module to build before telling you to restart. With Secure Boot on, you must have enrolled the akmods key first ([RPM Fusion guide](https://rpmfusion.org/Howto/Secure%20Boot)). |
| Arch, EndeavourOS, Manjaro | `pacman -Syu` | Arch only supports full system upgrades, so this updates **everything**. |
| Others | – | Shows card details only. Pull requests welcome. |

On Debian, Fedora and Arch the app updates a driver you've already installed,
but it won't do the first-time install. Those first installs need choices
(repositories, Secure Boot keys, legacy cards) that are better made by hand.

## Install

```sh
git clone https://github.com/<you>/gpu-dashboard.git
cd gpu-dashboard
sh install.sh
```

Then search your application menu for **GPU Dashboard**.
`install.sh` installs PyQt6 and pciutils from your distro, copies the app to
`~/.local/share/gpu-dashboard` and adds a menu entry. `sh uninstall.sh` removes it
and leaves your driver alone.

Run it without installing: `python3 -m gpu_dashboard`

## How the code is organised (MVVM)

```
gpu_dashboard/
├── models/            Model: plain Python with no Qt, unit-tested
│   ├── system.py          running commands, /etc/os-release, Secure Boot state
│   ├── gpu.py             finding NVIDIA cards (lspci, nvidia-smi, /sys)
│   └── driver_backends.py one class per distro: how to check and update
├── services/
│   └── process_runner.py  runs long commands in the background (QProcess)
├── viewmodels/
│   └── main_viewmodel.py  turns model data into display-ready text, exposes the
│                          button actions, emits signals the View listens to
├── views/
│   └── main_window.py     widgets only: shows ViewModel data, forwards clicks
└── __main__.py            builds Model → ViewModel → View and wires them up
```

The View never reads hardware or runs commands. The ViewModel never touches
widgets. **Adding a distro** means writing one `DriverBackend` subclass in
`driver_backends.py` and adding it to `BACKENDS`.

## Tests

```sh
python3 -m unittest
```

## Licence

GPL-3.0-or-later (see [LICENSE](LICENSE)). PyQt6 is GPL-licensed, so the app is too.
