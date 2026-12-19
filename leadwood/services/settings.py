"""SERVICE: remembers the person's choices between runs.

Stored by Qt in ~/.config/leadwood/leadwood.conf.
"""

from PyQt6.QtCore import QSettings

from .. import APP_ID

# How often the figures are read, in seconds: faster than once a
# second adds load without showing more; slower than 10 makes the
# graphs too coarse.
MIN_REFRESH = 1
MAX_REFRESH = 10
DEFAULT_REFRESH = 2


class Settings:
    """The person's choices: live figures, refresh rate, update checks."""

    def __init__(self):
        """Open the settings file (Qt creates it on the first change)."""
        self._store = QSettings(APP_ID, APP_ID)

    def _flag(self, key, default):
        """Read a yes/no setting.

        Qt's settings file stores everything as text, so a saved True
        comes back as the word "true"; both forms are accepted.

        Arguments:
        key -- the setting's name
        default -- the value when it was never saved

        Returns:
        True or False.
        """
        value = self._store.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).lower() == "true"

    @property
    def live_figures(self):
        """Tell whether live figures are switched on.

        Returns:
        True (the default) or False.
        """
        return self._flag("live_figures", True)

    @live_figures.setter
    def live_figures(self, on):
        """Switch live figures on or off.

        Arguments:
        on -- True to read live figures
        """
        self._store.setValue("live_figures", on)

    @property
    def check_app_updates(self):
        """Tell whether the app checks for new versions at start.

        Returns:
        True (the default) or False.
        """
        return self._flag("check_app_updates", True)

    @check_app_updates.setter
    def check_app_updates(self, on):
        """Switch the start-up check for new versions on or off.

        Arguments:
        on -- True to check
        """
        self._store.setValue("check_app_updates", on)

    @property
    def refresh_seconds(self):
        """Give how often the figures are refreshed.

        Returns:
        Seconds, always between MIN_REFRESH and MAX_REFRESH, even if
        the file was edited by hand.
        """
        try:
            seconds = int(self._store.value("refresh_seconds",
                                            DEFAULT_REFRESH))
        except (TypeError, ValueError):
            return DEFAULT_REFRESH
        return max(MIN_REFRESH, min(MAX_REFRESH, seconds))

    @refresh_seconds.setter
    def refresh_seconds(self, seconds):
        """Set how often the figures are refreshed.

        Arguments:
        seconds -- the new interval
        """
        self._store.setValue("refresh_seconds", int(seconds))

    @property
    def panel_enabled(self):
        """Tell whether the panel widget is switched on.

        Returns:
        True or False (the default).
        """
        return self._flag("panel_enabled", False)

    @panel_enabled.setter
    def panel_enabled(self, on):
        """Switch the panel widget on or off.

        Arguments:
        on -- True to show it
        """
        self._store.setValue("panel_enabled", on)

    @property
    def panel_widget_loaded(self):
        """Give the widget change the panel is known to have loaded.

        Returns:
        The installed widget's change time (seconds since 1970) when it
        was last added to the running panel, or 0.0.
        """
        try:
            return float(self._store.value("panel_widget_loaded", 0.0))
        except (TypeError, ValueError):
            return 0.0

    @panel_widget_loaded.setter
    def panel_widget_loaded(self, stamp):
        """Remember that the panel loaded the widget as it is now.

        Arguments:
        stamp -- the installed widget's change time, or None
        """
        self._store.setValue("panel_widget_loaded", float(stamp or 0.0))

    @property
    def last_seen_version(self):
        """Give the version whose release notes were last shown.

        Returns:
        The version, or '' when notes have never been shown.
        """
        return str(self._store.value("last_seen_version", ""))

    @last_seen_version.setter
    def last_seen_version(self, version):
        """Remember that a version's release notes were shown.

        Arguments:
        version -- the version
        """
        self._store.setValue("last_seen_version", version)

    @property
    def is_new(self):
        """Tell whether the app has never saved a setting on this computer.

        Used to tell a fresh install (no release notes needed) from an
        update of a copy that has been used before.

        Returns:
        True when the settings file holds nothing yet.
        """
        return not self._store.allKeys()

    @property
    def panel_login(self):
        """Tell whether the tray icon starts at login.

        Returns:
        True or False (the default).
        """
        return self._flag("panel_login", False)

    @panel_login.setter
    def panel_login(self, on):
        """Start the tray icon at login, or stop doing so.

        Arguments:
        on -- True to start at login
        """
        self._store.setValue("panel_login", on)

    @property
    def power_never_ask(self):
        """Tell whether the person chose "don't ask for my password
        again" for the processor power reader.

        The rule itself lives in a root-only folder the app can't
        read, so the choice is remembered here as well.

        Returns:
        True or False (the default).
        """
        return self._flag("power_never_ask", False)

    @power_never_ask.setter
    def power_never_ask(self, on):
        """Remember the "don't ask again" choice.

        Arguments:
        on -- True when the rule was installed
        """
        self._store.setValue("power_never_ask", on)
