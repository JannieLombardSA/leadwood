"""Stand-in for the app's old package, so old copies can update.

Until version 0.5.0 the app was called GPU Dashboard and its package
gpu_dashboard. A copy installed then updates itself by replacing its
gpu_dashboard folder with the one in the newest release. Each release
therefore carries this small package under the old name, with the
Leadwood app inside it (tools/make_release.sh puts it there). Starting
it moves the app to its new folder; see __main__.py.

After the move, Leadwood leaves this package (without the app inside)
in the old folder, so an old panel widget that is still running keeps
working until the panel restarts; see panel_cli.py.

Copyright (C) 2026 Jan Louis Lombard.
Licensed under the GNU General Public License v3.0 or later.
"""
