# Installing GPU Dashboard

No terminal needed. These steps use KDE's file manager (Dolphin). On Linux Mint
(Nemo) and other desktops the menu names differ slightly.

## 1. Download

Go to the [latest release](https://github.com/JannieLombardSA/gpu-dashboard/releases/latest)
and download **gpu-dashboard-<version>.tar.gz**.

## 2. Unpack

Right-click the downloaded file → **Extract → Extract archive here** (Mint: **Extract Here**).
You now have a folder called `gpu-dashboard-<version>`.

## 3. Run the installer

1. Open the folder.
2. Right-click **install.sh** → **Properties** → **Permissions** → tick
   **Is executable** (Mint: **Allow executing file as program**) → **OK**.
3. Double-click **install.sh** and choose **Execute** (or **Run**).
4. If your system is missing PyQt6 or pciutils, your desktop asks for your password
   once to install them from your distribution's repositories.
5. A window says it's installed and offers to open it.

From now on, find it in your application menu: search for **GPU Dashboard**.

### Prefer the terminal?

```sh
cd ~/Downloads/gpu-dashboard-*
sh install.sh
```

## 4. Optional: put it on your panel

Open **Settings and about** → **Panel widget** → tick **Show GPU Dashboard on the panel**,
then tick the figures you want.

- **KDE Plasma**: the widget is added to your panel for you. If Plasma doesn't allow
  that, right-click the panel → **Add Widgets** → search for **GPU Dashboard**.
- **Linux Mint and other desktops**: an icon appears in the system tray. Tick
  **Start GPU Dashboard in the tray when I log in** to have it there every time.

## Only download from here

The only official source of GPU Dashboard is
**<https://github.com/JannieLombardSA/gpu-dashboard>**. Its releases page is also the only
place the built-in updater downloads from.

## Where drivers come from

The app never downloads drivers from websites. When you click **Update**, it asks your
system's own package manager to fetch the NVIDIA driver or Mesa (AMD and Intel) from your
distribution's official repositories. The **Driver** page shows the exact server and who
packaged and signed it, and warns you if it would come from anywhere unofficial.

## Updating

A bar appears at the top of the app when a new version is out. Click it, then
**Install update**, and let the app restart. No password needed. The update is
downloaded only from this project's GitHub releases and its SHA-256 checksum is checked
first. A panel widget you switched on is updated at the next start.

## Removing

Double-click **uninstall.sh** in the same folder (or run `sh uninstall.sh`). It also takes
the panel widget off your panel and removes the start-at-login entry. Your drivers are
left exactly as they are.

## Something not working?

| What you see | What to do |
|---|---|
| Double-clicking `install.sh` opens a text editor | Do step 3.2, then try again. |
| "No NVIDIA, AMD or Intel graphics was found" | A graphics chip can be switched off in the computer's firmware (BIOS) settings. |
| Intel GPU load shows "–" | Intel needs extra system permissions for this figure. Everything else works. |
| Power draw or fan show "–" | Many laptop chips don't report these. That's normal. |
| No tray icon on GNOME | GNOME needs the *AppIndicator and KStatusNotifierItem* extension for tray icons. |
| The app won't start after an update | Run `install.sh` again from a fresh download. It repairs the install. |

Still stuck? [Open an issue](https://github.com/JannieLombardSA/gpu-dashboard/issues)
and paste the text from **Details → Copy full report**.
