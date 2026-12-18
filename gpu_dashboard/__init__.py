"""GPU Dashboard: see your graphics card's details and keep its driver
up to date, without using the terminal.

Copyright (C) 2026 Jan Louis Lombard.
Licensed under the GNU General Public License v3.0 or later.
"""

__version__ = "0.3.0"
APP_ID = "gpu-dashboard"

# Where the app looks for new versions: GitHub "owner/repository".
# Leave empty to switch app updates off.
UPDATE_REPO = "JannieLombardSA/gpu-dashboard"
PROJECT_URL = "https://github.com/" + UPDATE_REPO if UPDATE_REPO else ""

# Where people who want overclocking or fan curves are sent.
LACT_URL = "https://github.com/ilya-zlobintsev/LACT"
