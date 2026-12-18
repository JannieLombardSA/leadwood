"""SERVICE: remembers the person's choices between runs.

Stored by Qt in ~/.config/gpu-dashboard/gpu-dashboard.conf.
"""

from PyQt6.QtCore import QSettings

from .. import APP_ID

MIN_REFRESH = 1
MAX_REFRESH = 10
DEFAULT_REFRESH = 2


class Settings:
    """The person's choices: live figures, refresh rate, update checks."""

    def __init__(self):
        """Open the settings file."""
        self._store = QSettings(APP_ID, APP_ID)

    def _flag(self, key, default):
        """Return a stored yes/no setting."""
        value = self._store.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).lower() == "true"

    @property
    def live_figures(self):
        """Return True when live figures are switched on."""
        return self._flag("live_figures", True)

    @live_figures.setter
    def live_figures(self, on):
        """Switch live figures on or off."""
        self._store.setValue("live_figures", on)

    @property
    def check_app_updates(self):
        """Return True when the app checks for new versions at start."""
        return self._flag("check_app_updates", True)

    @check_app_updates.setter
    def check_app_updates(self, on):
        """Switch the start-up check for new versions on or off."""
        self._store.setValue("check_app_updates", on)

    @property
    def refresh_seconds(self):
        """Return how often (seconds) the figures are refreshed."""
        try:
            seconds = int(self._store.value("refresh_seconds",
                                            DEFAULT_REFRESH))
        except (TypeError, ValueError):
            return DEFAULT_REFRESH
        return max(MIN_REFRESH, min(MAX_REFRESH, seconds))

    @refresh_seconds.setter
    def refresh_seconds(self, seconds):
        """Set how often (seconds) the figures are refreshed."""
        self._store.setValue("refresh_seconds", int(seconds))

    @property
    def panel_enabled(self):
        """Return True when the panel widget is switched on."""
        return self._flag("panel_enabled", False)

    @panel_enabled.setter
    def panel_enabled(self, on):
        """Switch the panel widget on or off."""
        self._store.setValue("panel_enabled", on)

    @property
    def panel_login(self):
        """Return True when the tray icon starts at login."""
        return self._flag("panel_login", False)

    @panel_login.setter
    def panel_login(self, on):
        """Start the tray icon at login, or stop doing so."""
        self._store.setValue("panel_login", on)
