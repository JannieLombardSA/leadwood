# Changelog

## 0.3.4

- **Report a problem**: point at the part of the app that isn't working (or pick it from a
  list), describe it, check exactly what is sent, and open a filled-in GitHub issue. Personal
  folder names are removed. Sidebar button, Settings and about, or Ctrl+Shift+R.
- **Errors are caught**: a fault in the app's own code no longer closes the app. It is logged
  with the exact file, line and function, and a bar offers to report it with the error attached.
- **Better logs**: every log line names the function and line it came from; background
  errors keep their full trace; failed driver updates log the end of their output; the panel
  widget has its own log. Settings and about → Open log folder.
- **What's new**: a short release note shows once after each update.

## 0.3.3

- Code documentation brought up to the coding standard: every function
  now describes its arguments and what it returns, and the code is
  commented where it isn't obvious (units, command output it reads,
  regular expressions, workarounds and why they're needed).
- The standard checker now enforces this, so a release can't go out
  without it.
- No change to how the app works.

## 0.3.2

- Fixed: the panel widget was drawn zero pixels wide, so nothing showed on the
  panel. It now gives Plasma its size explicitly and was tested on Plasma 6.6
  (panel and desktop).

## 0.3.1

- Panel widget: always shows the GPU Dashboard icon, so it can't be an empty gap
  on the panel; if the figures can't be read, hovering shows why.
- The app now checks that Plasma really added the widget, instead of assuming it.
- The application menu shows the new name after an update (it kept the old
  "GPU Dashboard for NVIDIA" name before).

## 0.3.0

- Renamed to **GPU Dashboard**: now works with **AMD and Intel** graphics as well as
  NVIDIA, and finds every card by itself (including laptops with two chips).
- **Mesa updates** for AMD and Intel, from your distribution's own repositories, with
  the same source checks as NVIDIA drivers.
- Supports **Linux Mint** and **CachyOS** (and other Arch-based systems).
- **Panel widget**: a KDE Plasma panel widget, or a system tray icon on other desktops,
  showing the figures you choose for the card you choose.
- Starting the app again brings the open window forward instead of opening a second one.
- Overclocking and fan curves are left to LACT; the Overview links to it.
- Interface follows the GUI guidelines: three text sizes, no blue text, status shown as
  icon plus word, keyboard shortcuts (Ctrl+1 to Ctrl+5, F5, Ctrl+Q), readable line lengths.
- Code restructured to the coding standard: every word in one words file, every colour
  and size in one style file, daily log files, checked automatically on every release.
- Fixed: page names in the sidebar could overlap; long text could be cut off.

## 0.2.3

- Fixed: the driver Update button was available when already up to date.
- Fixed: values on the Driver page were cut off with KDE's Breeze style.

## 0.2.2

- The Driver page shows who made, packaged and signed the driver and the exact download server.

## 0.2.1

- The app shows where its own updates are downloaded from.

## 0.2.0

- Install guide, more figures with history graphs, new interface, in-app updates.
