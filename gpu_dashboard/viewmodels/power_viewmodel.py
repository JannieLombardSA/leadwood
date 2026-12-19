"""VIEWMODEL: the processor power figure, which needs a password.

The processor's energy counter is readable only by root. This
ViewModel sets up and starts GPU Dashboard's small root reader (see
models/cpu_power.py) only when the person asks, and explains each
state on the power tile:

- off: not started yet; "Show power draw" starts it
- asking: the one-off setup is waiting for the password
- starting: the reader is starting (it may ask for the password)
- running: the reader reports every few seconds
- cancelled: the password window was closed; nothing changes
- unsupported: no energy counter, or no pkexec on this system

After a password, the reader keeps running until the app closes, so
the password is asked once per session at most, or never when the
person chose "Don't ask for my password again".
"""

import logging
import subprocess
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from ..models import cpu_power
from .jobs import Background
from .system_tiles import PowerView

LOG = logging.getLogger(__name__)


class PowerViewModel(QObject):
    """Starts the power reader on request and passes its figures on."""

    # PowerView for the tile; sent on every change of state or figure.
    changed = pyqtSignal(object)
    # Used by the reading thread to hand a line to the main thread.
    _line = pyqtSignal(str)
    _ended = pyqtSignal(int)
    # Words to show under the Settings choice after a change.
    settingStatus = pyqtSignal(str)

    def __init__(self, context, parent=None):
        """Set up the power figure; nothing starts until asked.

        Arguments:
        context -- the shared AppContext
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._jobs = Background()
        self._process = None      # the running reader, if any
        self.view = PowerView(reason=self._idle_reason())
        self._line.connect(self._on_line)
        self._ended.connect(self._on_ended)

    @property
    def supported(self):
        """Tell whether power can be shown on this computer at all.

        Returns:
        True when there is an energy counter and pkexec.
        """
        return cpu_power.has_counter() and cpu_power.has_pkexec()

    @property
    def never_ask(self):
        """Tell whether "Don't ask for my password again" is chosen.

        Returns:
        True or False.
        """
        return self._c.settings.power_never_ask

    @property
    def can_show(self):
        """Tell whether the "Show power draw" button should be offered.

        Returns:
        True when supported and not already running or asking.
        """
        return self.supported and self.view.reason in (
            "cpu.power.off", "cpu.power.cancelled")

    def start_if_allowed(self):
        """Start without asking, if the person allowed that earlier.

        Called at app start: with "don't ask again" chosen and the
        reader installed and current, the figure simply appears.
        """
        if self.supported and self.never_ask and cpu_power.reader_current():
            self._start_reader()

    def show_power(self, never_ask):
        """Start the reader at the person's request.

        Sets the reader up first (one password) when it isn't
        installed, is out of date, or the "don't ask" choice changed;
        the desktop remembers that password for a few minutes, so
        starting the reader straight after doesn't ask again.

        Arguments:
        never_ask -- the person's "Don't ask for my password again"
                     choice in the explanation window
        """
        if not self.supported or self._process is not None:
            return
        if cpu_power.reader_current() and never_ask == self.never_ask:
            self._start_reader()
            return
        self._set(reason="cpu.power.asking")
        self._jobs.run(lambda: self._run(cpu_power.setup_command(never_ask)),
                       lambda code: self._on_setup(code, never_ask))

    def set_never_ask(self, on):
        """Change the "don't ask again" choice from Settings.

        This changes a system rule, so the desktop asks for the
        password once.

        Arguments:
        on -- True to stop asking, False to ask again each session
        """
        self._jobs.run(lambda: self._run(cpu_power.setup_command(on)),
                       lambda code: self._on_setting(code, on))

    def remove(self):
        """Remove the reader and any rule from the system (password)."""
        self._jobs.run(lambda: self._run(cpu_power.remove_command()),
                       self._on_removed)

    # ---- running commands ---------------------------------------------

    @staticmethod
    def _run(command):
        """Run a pkexec command and wait (in the background).

        Arguments:
        command -- the command list

        Returns:
        Its exit code; 127 when pkexec itself couldn't be started.
        """
        LOG.info("Running %s", " ".join(command))
        try:
            return subprocess.run(command, stdin=subprocess.DEVNULL,
                                  capture_output=True, check=False
                                  ).returncode
        except OSError as error:
            LOG.warning("Could not run %s: %s", command[0], error)
            return cpu_power.PKEXEC_DISMISSED[-1]

    def _start_reader(self):
        """Start the reader and a thread that reads its output.

        Python's subprocess is used rather than QProcess: the reader
        runs as root, so the app can't stop it; it stops by itself
        when the app closes and its output pipe breaks. QProcess would
        try to kill it on closing and wait for it.
        """
        seconds = self._c.settings.refresh_seconds
        try:
            self._process = subprocess.Popen(
                cpu_power.reader_command(seconds), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except OSError as error:
            LOG.warning("Could not start the power reader: %s", error)
            self._set(reason="cpu.power.failed")
            return
        # With "ask" the desktop may show its password window now.
        self._set(reason="cpu.power.starting")
        threading.Thread(target=self._pump, args=(self._process,),
                         daemon=True).start()

    def _pump(self, process):
        """Hand each line the reader prints to the main thread.

        Runs on its own thread; signals carry the lines across safely.

        Arguments:
        process -- the reader's Popen
        """
        for line in process.stdout:
            self._line.emit(line)
        self._ended.emit(process.wait())

    # ---- results ------------------------------------------------------

    def _on_line(self, line):
        """Take in one figure from the reader.

        Arguments:
        line -- what it printed, e.g. "23.4"
        """
        watts = cpu_power.parse_watts(line)
        if watts is not None:
            self.view = PowerView(watts=watts)
            self.changed.emit(self.view)

    def _on_ended(self, code):
        """Explain why the reader stopped.

        Arguments:
        code -- its exit code
        """
        self._process = None
        LOG.info("Power reader stopped (exit code %s)", code)
        if code in cpu_power.PKEXEC_DISMISSED:
            self._set(reason="cpu.power.cancelled")
        elif code == cpu_power.NO_COUNTER:
            self._set(reason="cpu.power.unsupported")
        else:
            self._set(reason="cpu.power.failed")

    def _on_setup(self, code, never_ask):
        """Start the reader once it is set up.

        Arguments:
        code -- the setup's exit code, or an Exception
        never_ask -- the "don't ask again" choice it was set up with
        """
        if code == 0:
            self._c.settings.power_never_ask = never_ask
            self._start_reader()
        elif code in cpu_power.PKEXEC_DISMISSED:
            self._set(reason="cpu.power.cancelled")
        else:
            LOG.warning("Power reader setup failed: %s", code)
            self._set(reason="cpu.power.failed")

    def _on_setting(self, code, on):
        """Report how changing the "don't ask again" choice went.

        Arguments:
        code -- the setup's exit code, or an Exception
        on -- the choice that was asked for
        """
        if code == 0:
            self._c.settings.power_never_ask = on
            key = "power_settings.never_ask_on" if on \
                else "power_settings.never_ask_off"
        elif code in cpu_power.PKEXEC_DISMISSED:
            key = "power_settings.unchanged"
        else:
            key = "power_settings.failed"
        self.settingStatus.emit(self._w.t(key))

    def _on_removed(self, code):
        """Report how removing the reader went.

        Arguments:
        code -- the exit code, or an Exception
        """
        if code == 0:
            self._c.settings.power_never_ask = False
            self.settingStatus.emit(self._w.t("power_settings.removed"))
        elif code in cpu_power.PKEXEC_DISMISSED:
            self.settingStatus.emit(self._w.t("power_settings.unchanged"))
        else:
            self.settingStatus.emit(self._w.t("power_settings.failed"))

    def _idle_reason(self):
        """Choose the tile's words before anything has started.

        Returns:
        A words key: why it can't be shown, or how to show it.
        """
        if not cpu_power.has_counter():
            return "cpu.power.unsupported"
        if not cpu_power.has_pkexec():
            return "cpu.power.no_pkexec"
        return "cpu.power.off"

    def _set(self, reason):
        """Change the tile's state and announce it.

        Arguments:
        reason -- the words key explaining the state
        """
        self.view = PowerView(reason=reason)
        self.changed.emit(self.view)
