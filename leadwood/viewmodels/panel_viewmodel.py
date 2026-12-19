"""VIEWMODEL: the panel widget setting.

On KDE Plasma it installs a small panel widget (a plasmoid) that runs
the panel reader. On other desktops (Cinnamon on Mint, GNOME, Xfce) it
shows a system tray icon whose tooltip carries the figures.
"""

import logging

from PyQt6.QtCore import QObject, pyqtSignal

from ..models.panel import (PANEL_FIGURES, PanelConfig, is_plasma,
                            launch_command, load_config, save_config,
                            set_autostart)
from ..models.plasma_widget import (PlasmaWidget, WidgetCommands,
                                    needs_reload, widget_updated)
from .details import display_name
from .jobs import Background
from .panel_text import PanelSources, panel_reading

LOG = logging.getLogger(__name__)
MS_PER_SECOND = 1000
# (figure, words key of its name), for the Settings check boxes; the
# same names as the Overview tiles.
FIGURE_WORDS = (("temp", "tile.temp.title"), ("util", "tile.load.title"),
                ("memory", "tile.memory.title"),
                ("power", "tile.power.title"),
                ("clock", "tile.clock.title"), ("fan", "tile.fan.title"),
                ("cpu_temp", "cpu.temp.title"),
                ("cpu_load", "cpu.load.title"), ("ram", "ram.title"))


class PanelViewModel(QObject):
    """Turns the panel widget on and off and keeps its choices."""

    statusChanged = pyqtSignal(str)      # words to show under the card
    trayChanged = pyqtSignal(bool)       # show or hide the tray icon
    readingChanged = pyqtSignal(object)  # PanelReading for the tray
    cardsChanged = pyqtSignal(object)    # tuple of (slot, name)
    # The panel still runs an older widget than the installed one.
    reloadSuggested = pyqtSignal()

    def __init__(self, context, parent=None):
        """Set up the panel setting.

        Arguments:
        context -- the shared AppContext
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._ctx = context
        self._w = context.words
        self._widget = PlasmaWidget()
        self._jobs = Background()
        self.plasma = is_plasma()
        self.config = load_config()
        self._system = None     # the latest SystemSnapshot

    @property
    def enabled(self):
        """Tell whether the panel widget is switched on.

        Returns:
        True or False.
        """
        return self._ctx.settings.panel_enabled

    @property
    def start_at_login(self):
        """Tell whether the tray icon starts at login.

        Returns:
        True or False.
        """
        return self._ctx.settings.panel_login

    @property
    def note(self):
        """Explain what the panel widget does on this desktop.

        Returns:
        The Plasma-widget explanation on KDE, the tray-icon one
        elsewhere.
        """
        key = ("panel_settings.note_plasma" if self.plasma
               else "panel_settings.note_tray")
        return self._w.t(key)

    def figure_choices(self):
        """List the figures for the Settings check boxes.

        Returns:
        A list of (figure, its name, whether it is chosen).
        """
        return [(key, self._w.t(word), key in self.config.figures)
                for key, word in FIGURE_WORDS]

    def start(self):
        """Show the tray icon, or refresh the Plasma widget's files.

        Refreshing keeps the widget in step after an app update. The
        panel only loads an updated widget when it restarts, so if it
        runs an older one, a reload is offered (reloadSuggested).
        """
        if not self.enabled:
            return
        if self.plasma:
            loaded = self._ctx.settings.panel_widget_loaded
            self._jobs.run(lambda: self._refresh_widget(loaded),
                           self._on_refreshed)
        else:
            self.trayChanged.emit(True)

    def set_enabled(self, on):
        """Switch the panel widget on or off.

        Arguments:
        on -- True to show it
        """
        self._ctx.settings.panel_enabled = on
        if self.plasma:
            self._plasma_switch(on)
            return
        self.trayChanged.emit(on)
        self.statusChanged.emit(self._w.t("panel_settings.tray_on")
                                if on else "")

    def set_figure(self, key, on):
        """Add a figure to the panel, or take it off.

        The chosen figures are rebuilt in PANEL_FIGURES order, so the
        panel's order doesn't depend on the order of the clicks.

        Arguments:
        key -- the figure, e.g. "power"
        on -- True to show it
        """
        chosen = [k for k in PANEL_FIGURES
                  if (k == key and on)
                  or (k != key and k in self.config.figures)]
        self._save(PanelConfig(tuple(chosen), self.config.card))

    def set_card(self, slot):
        """Choose which card the panel shows.

        Arguments:
        slot -- the card's PCI slot
        """
        self._save(PanelConfig(self.config.figures, slot))

    def set_start_at_login(self, on):
        """Start the tray icon at login, or stop doing so.

        Arguments:
        on -- True to start at login
        """
        self._ctx.settings.panel_login = on
        set_autostart(self._w.t("app.name"), on)

    def take_system(self, snapshot):
        """Keep the latest processor and memory reading for the tray.

        Arguments:
        snapshot -- the SystemSnapshot
        """
        self._system = snapshot

    def take_cards(self, gpus):
        """Pass the latest reading to the Settings card and tray icon.

        The Plasma widget reads the cards itself, so only the tray
        needs the figures from here.

        Arguments:
        gpus -- the GpuInfo of every card
        """
        self.cardsChanged.emit(tuple((g.slot, display_name(self._w, g))
                                     for g in gpus))
        if self.enabled and not self.plasma:
            self.readingChanged.emit(
                panel_reading(self._w, PanelSources(tuple(gpus),
                                                    self._system),
                              self.config))

    def _save(self, config):
        """Keep and save new panel choices.

        The Plasma widget's reader loads the file on every reading,
        so changes appear on the panel within one refresh.

        Arguments:
        config -- the new PanelConfig
        """
        self.config = config
        save_config(config)

    def _plasma_switch(self, on):
        """Install and add the Plasma widget, or remove it.

        Both run in the background: kpackagetool6 and Plasma can take
        a moment and the window must not freeze.

        Arguments:
        on -- True to add it, False to remove it
        """
        if not on:
            self._jobs.run(self._widget.remove, self._on_removed)
            return
        save_config(self.config)
        self.statusChanged.emit(self._w.t("panel_settings.working"))
        self._jobs.run(self._install, self._on_installed)

    def reload_panel(self):
        """Restart the panel so it shows the installed widget.

        Runs in the background: the panel takes a moment to come back.
        """
        self.statusChanged.emit(self._w.t("panel_reload.working"))
        self._jobs.run(self._widget.reload_panel, self._on_reloaded)

    def _refresh_widget(self, loaded):
        """Bring the installed widget up to date (in the background).

        Arguments:
        loaded -- the widget change the panel is known to have loaded

        Returns:
        True if the panel runs an older widget and should reload.
        """
        self._widget.install(self._commands())
        return needs_reload(widget_updated(), self._widget.panel_started(),
                            loaded)

    def _on_refreshed(self, stale):
        """Offer a panel reload if the panel runs an older widget.

        Arguments:
        stale -- True if it does; an Exception if checking failed
        """
        if isinstance(stale, Exception):
            LOG.warning("Couldn't refresh the panel widget: %s", stale)
        elif stale:
            LOG.info("The panel runs an older widget; offering a reload")
            self.reloadSuggested.emit()

    def _on_reloaded(self, result):
        """Say how reloading the panel went.

        Arguments:
        result -- True if the panel restarted; False or an Exception
                  if not
        """
        done = result is True
        LOG.info("Panel reload %s", "done" if done else "failed")
        self.statusChanged.emit(self._w.t(
            "panel_reload.done" if done else "panel_reload.failed"))

    def _install(self):
        """Install the widget and add it to the panel (in the background).

        Returns:
        The words key describing the outcome: added; installed but
        not added (the person can add it by hand); or failed.
        """
        if not self._widget.install(self._commands()):
            return "panel_settings.failed"
        if not self._widget.add_to_panel():
            return "panel_settings.installed_only"
        return "panel_settings.added"

    def _commands(self):
        """Build what the Plasma widget runs, and how often.

        Returns:
        WidgetCommands: the reader, the opener, and the app's refresh
        rate in milliseconds.
        """
        seconds = self._ctx.settings.refresh_seconds
        return WidgetCommands(launch_command("leadwood.panel_cli"),
                              launch_command("leadwood"),
                              seconds * MS_PER_SECOND)

    def _on_installed(self, result):
        """Show how installing the widget went.

        Arguments:
        result -- the outcome's words key, or an Exception
        """
        key = result
        if isinstance(result, Exception):
            LOG.error("Panel widget install failed: %s", result)
            key = "panel_settings.failed"
        LOG.info("Panel widget: %s", key)
        if key == "panel_settings.added":
            # The running panel loaded this widget as it was added.
            self._ctx.settings.panel_widget_loaded = widget_updated()
        self.statusChanged.emit(self._w.t(key))

    def _on_removed(self, _result):
        """Say the widget has been taken off the panel.

        Arguments:
        _result -- not used
        """
        self.statusChanged.emit(self._w.t("panel_settings.removed"))
