# Changelog

## 0.5.2

- **The app reloads the KDE panel for you.** Plasma keeps showing the panel widget it
  loaded until the panel restarts, so after an update the widget could stay outdated until
  the next login. Leadwood now notices when the panel started before its widget was last
  updated, and asks whether to reload the panel; one click on Yes does it (the panel
  disappears for a moment, open windows are not affected).
- The widget is only reinstalled when it actually changed, so the panel is never reported
  as outdated without reason.

## 0.5.1

- **Fixed: the KDE panel widget showed "No module named 'gpu_dashboard'" after updating
  to 0.5.0.** Plasma keeps running the widget it loaded until the panel restarts, and that
  old widget still called the old install folder, which 0.5.0 had removed. The old folder
  now keeps a small forwarder that passes those calls on to Leadwood, and copies that
  already moved over with 0.5.0 get the forwarder back on their next start. From the next
  login the panel runs the updated widget and no longer needs it.

## 0.5.0

- **Renamed to Leadwood.** Now that the app watches the processor and memory too, the old
  name no longer fitted, and it was hard to find among the many projects called
  "GPU dashboard". The project now lives at github.com/JannieLombardSA/leadwood (the old
  address forwards there).
- **Existing copies move over by themselves**: update as usual, and on its first start
  Leadwood moves the settings, language choice and logs from the old folders, replaces the
  old menu and start-at-login entries, and removes the old install folder. The Plasma panel
  widget stays where it was on the panel. The processor power reader and its password
  choice are not affected.
- The menu entry now has the reverse-domain ID `io.github.jannielombardsa.Leadwood`, and
  finds the app for searches such as "system monitor", "cpu" or "gpu dashboard".
- A short description ("Graphics and system monitor") now shows under the name.

## 0.4.4

- **Says when built-in graphics are switched off**: if the processor has Intel or AMD
  graphics built in but Linux can't see them (usually Discrete Graphics mode in the BIOS
  or UEFI settings), the Overview explains this in plain words and says which setting
  brings them back. Virtual machines are left out, and processors without built-in
  graphics (F and X models) are never flagged.
- The hybrid-graphics badge only shows when two graphics chips are actually found.
- Processor names are shown plainly ("Intel Core i5-9300H" rather than
  "Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz").

## 0.4.3

- **Built-in Intel graphics show more** (issue #4): temperature now comes from the
  processor's sensor (the graphics share its chip, and the tile says so), and load is the
  share of time the graphics are awake, from the driver's power-saving sleep counter. Both
  need no extra permissions. Older chips such as 3rd-generation Core (Ivy Bridge) included.
- **Update check works on busy connections**: when GitHub's API refuses because too many
  requests came from the same internet connection, the app finds the newest release through
  its web page instead. Downloads are still checked against the published checksums.

## 0.4.2

- **Responsive layout**: pages rearrange to the window's width instead of using fixed
  columns. Tiles go three, two or one to a row; core bars fill the row (all 16 on a wide
  screen); the busiest-programs tables and Details cards sit side by side or stack; rows of
  buttons and the card buttons in the header stack when they don't fit.
- The window can now be as narrow as 680 pixels (half a 1366-pixel laptop screen), with no
  sideways scrolling on any page, in English and Afrikaans.

## 0.4.1

- Fixed: on a window shorter than the Overview, its tiles were squeezed until the figures ran
  over the titles and graphs. The Overview now scrolls instead, and tiles never shrink
  below their natural height.
- Fixed: a sideways scroll bar in the page menu when a page name (in Afrikaans) was too wide;
  long names now wrap.
- Every page now fits the narrowest window without sideways scrolling, in English and
  Afrikaans (tile titles and the graph line wrap; panel figure boxes sit in rows of three).

## 0.4.0

- **CPU & RAM**: a new page with processor temperature, load, clock speed and power draw,
  memory and swap use, a bar per core, and the busiest programs by processor and by memory.
  The Overview gets a one-line summary, and the panel widget and tray can show CPU
  temperature, CPU load and RAM. (Suggested by users in issues #2 and #3.)
- **Processor power draw** asks for your password at most once per session, after
  explaining why; or never, if you tick "Don't ask for my password again" (explained in the
  window). Only a tiny root reader is unlocked, never the counter itself. It can be changed
  or removed under Settings and about, and `uninstall.sh` removes it.

## 0.3.7

- **No GitHub account needed**: Report a problem and Suggest a feature can send straight to
  the project through a small relay (`relay/`), so nobody has to sign in or make an account.
  The window says clearly that it becomes a public issue. If the relay is ever unavailable,
  the app says so, keeps the text and offers Copy.

## 0.3.6

- **Suggest a feature**: give an idea a name, say what it should do and (optionally) how it
  would help, and open it as a feature request on GitHub with everything filled in. In the
  sidebar under "Report a problem", and under Settings and about. English and Afrikaans.

## 0.3.5

- **Afrikaans**: the whole app, its messages and its release notes are now also in
  Afrikaans. Choose under Settings and about → Language; "same as the computer" follows the
  desktop's language. The change shows after the app restarts; the panel widget follows too.
- Numbers are written the language's way (1,785.5 in English, 1 785,5 in Afrikaans).
- Anything a translation is missing is shown in English instead of a blank.
- Adding a language is one new words file, with no code change (see README).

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
