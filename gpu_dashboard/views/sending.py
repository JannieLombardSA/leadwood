"""VIEW helper: the Send button's behaviour, shared by "Report a
problem" and "Suggest a feature".

Both windows send the same way: Send posts the text through the
feedback relay (no GitHub account needed) and the window closes with a
thank-you; if it fails, the window stays open with the reason, so
nothing typed is lost. When the relay isn't set up, the same button
opens a filled-in GitHub issue in the browser instead.
"""

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication


class SendingMixin:
    """Adds sending to a feedback window.

    The window must have: _ui (the UiContext), _vm (a ViewModel with
    `sender`, issue_title(), issue_body(), preview() and link()),
    `missing` (the status line under the form), `send_button`, and
    the class attributes KIND ("problem" or "suggestion"), TITLE_KEY
    and DONE_KEY (the words for the browser fallback).
    """

    def connect_sending(self):
        """Listen for the outcome of sending; call once when built."""
        self._vm.sender.finished.connect(self._on_sent)

    def send_label(self):
        """Give the Send button's words.

        Returns:
        "Send" when the relay is set up, else "Open on GitHub".
        """
        key = ("send.button" if self._vm.sender.available
               else "report.open_github")
        return self._ui.words.t(key)

    def send_now(self):
        """Send through the relay, or open GitHub when there is none."""
        if not self._vm.sender.available:
            self._open_github()
            return
        self.send_button.setEnabled(False)
        self.missing.setText(self._ui.words.t("send.sending"))
        self._vm.sender.send(self.KIND, self._vm.issue_title(),
                             self._vm.issue_body())

    def _on_sent(self, ok, detail):
        """Close with thanks, or stay open and say what went wrong.

        Arguments:
        ok -- True when it was sent
        detail -- the issue's address when sent, else a words key
                  saying why not
        """
        w = self._ui.words
        self.send_button.setEnabled(True)
        if not ok:
            self.missing.setText(w.t(detail))
            return
        self.missing.setText("")
        self.accept()
        self._ui.dialogs.inform(w.t(self.TITLE_KEY),
                                w.t("send.done", url=detail))

    def copy_text(self):
        """Copy the whole text, for pasting anywhere."""
        QApplication.clipboard().setText(self._vm.preview())
        self.missing.setText(self._ui.words.t("report.copied"))

    def _open_github(self):
        """Open the filled-in issue in the browser and close the window.

        If the text is too long to fit in the address, the whole text
        is copied so the person can paste it; the message says so.
        """
        w = self._ui.words
        link = self._vm.link()
        if link is None:
            self.copy_text()
            self._ui.dialogs.inform(w.t(self.TITLE_KEY),
                                    w.t("report.no_github"))
            return
        if not link.complete:
            QApplication.clipboard().setText(self._vm.preview())
        QDesktopServices.openUrl(QUrl(link.url))
        self.accept()
        done = self.DONE_KEY if link.complete else "report.done_paste"
        self._ui.dialogs.inform(w.t(self.TITLE_KEY), w.t(done))
