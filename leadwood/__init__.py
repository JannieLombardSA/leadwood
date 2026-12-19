"""Leadwood: watch your graphics card, processor and memory, and keep
the graphics driver up to date, without using the terminal.

Until version 0.5.0 the app was called GPU Dashboard.

Copyright (C) 2026 Jan Louis Lombard.
Licensed under the GNU General Public License v3.0 or later.
"""

# Changing this on GitHub's main branch publishes a new release (see
# .github/workflows/release.yml).
__version__ = "0.5.2"
# The app's name for the system: the settings and log folders and the
# one-copy-at-a-time check use it.
APP_ID = "leadwood"
# The name of the menu entry and the icon, in the reverse-domain form
# freedesktop.org and Flathub expect. The desktop matches the open
# window to the menu entry (and its icon) by it.
DESKTOP_ID = "io.github.jannielombardsa.Leadwood"

# Where the app looks for new versions: GitHub "owner/repository".
# Leave empty to switch app updates off.
UPDATE_REPO = "JannieLombardSA/leadwood"
PROJECT_URL = "https://github.com/" + UPDATE_REPO if UPDATE_REPO else ""

# Where people who want overclocking or fan curves are sent.
LACT_URL = "https://github.com/ilya-zlobintsev/LACT"
