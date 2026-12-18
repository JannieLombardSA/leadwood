# Installing GPU Dashboard for NVIDIA

No terminal needed. These steps use KDE's file manager (Dolphin); other desktops
work the same way with slightly different menu names.

## 1. Download

Go to the [latest release](https://github.com/JannieLombardSA/gpu-dashboard/releases/latest)
and download **gpu-dashboard-<version>.tar.gz** (or use the green **Code → Download ZIP**
button on the project page).

## 2. Unpack

In Dolphin, right-click the downloaded file → **Extract → Extract archive here**.
You now have a folder called `gpu-dashboard-<version>`.

## 3. Run the installer

1. Open the folder.
2. Right-click **install.sh** → **Properties** → **Permissions** → tick
   **Is executable** → **OK**. (Only needed the first time; zip downloads lose this tick.)
3. Double-click **install.sh** and choose **Execute** (or **Run**).
4. If your system is missing PyQt6, your desktop asks for your password once to
   install it.
5. A window says it's installed and offers to open it.

From now on, find it in your application menu: search for **GPU Dashboard**.

### Prefer the terminal?

```sh
cd ~/Downloads/gpu-dashboard-*
sh install.sh
```

## Only download from here

The only official source of GPU Dashboard is
**<https://github.com/JannieLombardSA/gpu-dashboard>**. Its releases page is also the only
place the app's built-in updater downloads from. If you got the app anywhere else, delete
it and download it again from here.

## Where the NVIDIA driver comes from

The app never downloads drivers from websites. When you click **Update driver**, it asks
your system's own package manager to fetch the driver from your distribution's official
repositories. The **Driver** page shows the exact server and who packaged and signed the
driver, and warns you if it would come from anywhere unofficial.

## Updating

You don't need to download again. When a new version comes out, a yellow bar
appears at the top of the app. Click **See what's new** → **Install update**,
then let it restart. No password needed.

The update is downloaded only from this project's [GitHub releases](https://github.com/JannieLombardSA/gpu-dashboard/releases), and the app checks its SHA-256 checksum before installing. The exact download address is shown before you confirm.

(You can switch off the start-up check under **Settings & about**.)

## Removing

Double-click **uninstall.sh** in the same folder (or run `sh uninstall.sh`).
Your NVIDIA driver is left exactly as it is.

## Something not working?

| What you see | What to do |
|---|---|
| Double-clicking `install.sh` opens a text editor | Do step 3.2 (tick **Is executable**), then try again. Or right-click → **Open With** → **Konsole**. |
| "No NVIDIA graphics card found" | The app only works with NVIDIA cards. On some laptops the NVIDIA chip can be switched off in the BIOS. |
| Live figures show "Needs the NVIDIA driver" | Go to the **Driver** page and click **Install driver**. |
| Power draw or fan show "–" | Many laptop chips don't report these. That's normal. |
| The app won't start after an update | Run `install.sh` again from a fresh download – it repairs the install. |

Still stuck? [Open an issue](https://github.com/JannieLombardSA/gpu-dashboard/issues)
and paste the text from **Details → Copy full report**.
