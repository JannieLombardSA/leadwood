"""GPU Dashboard: see your graphics card's details and keep its driver
up to date, without using the terminal.

Copyright (C) 2026 Jan Louis Lombard.
Licensed under the GNU General Public License v3.0 or later.
"""

# Changing this on GitHub's main branch publishes a new release (see
# .github/workflows/release.yml).
__version__ = "0.3.3"
# The app's name for the system: settings folder, log folder, menu
# entry and window class all use it.
APP_ID = "gpu-dashboard"

# Where the app looks for new versions: GitHub "owner/repository".
# Leave empty to switch app updates off.
UPDATE_REPO = "JannieLombardSA/gpu-dashboard"
PROJECT_URL = "https://github.com/" + UPDATE_REPO if UPDATE_REPO else ""

# Where people who want overclocking or fan curves are sent.
LACT_URL = "https://github.com/ilya-zlobintsev/LACT"
