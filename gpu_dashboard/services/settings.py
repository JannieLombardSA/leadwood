"""SERVICE – remembers the user's choices between runs (~/.config/gpu-dashboard/)."""

from __future__ import annotations

from PyQt6.QtCore import QSettings

from .. import APP_ID


class Settings:
    def __init__(self):
        self._s = QSettings(APP_ID, APP_ID)

    def _bool(self, key: str, default: bool) -> bool:
        value = self._s.value(key, default)
        return value if isinstance(value, bool) else str(value).lower() == "true"

    @property
    def live_figures(self) -> bool:
        return self._bool("live_figures", True)

    @live_figures.setter
    def live_figures(self, on: bool):
        self._s.setValue("live_figures", on)

    @property
    def check_app_updates(self) -> bool:
        return self._bool("check_app_updates", True)

    @check_app_updates.setter
    def check_app_updates(self, on: bool):
        self._s.setValue("check_app_updates", on)

    @property
    def refresh_seconds(self) -> int:
        try:
            return max(1, min(10, int(self._s.value("refresh_seconds", 2))))
        except (TypeError, ValueError):
            return 2

    @refresh_seconds.setter
    def refresh_seconds(self, seconds: int):
        self._s.setValue("refresh_seconds", int(seconds))
