"""Runs slow work (reading hardware, downloads) off the main thread so the
window never freezes. Shared by all ViewModels."""

from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal


class _Signals(QObject):
    done = pyqtSignal(object)


class _Job(QRunnable):
    def __init__(self, fn: Callable[[], object]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn()
        except Exception as error:      # hand the error back instead of crashing
            result = error
        self.signals.done.emit(result)


class Background:
    """`background.run(fn, on_done)` – fn runs on a worker thread, on_done on the UI thread.
    on_done receives fn's result, or the Exception it raised."""

    def __init__(self):
        self._pool = QThreadPool.globalInstance()
        self._alive: set[_Job] = set()

    def run(self, fn: Callable[[], object], on_done: Callable[[object], None]) -> None:
        job = _Job(fn)
        self._alive.add(job)

        def finish(result, job=job):
            self._alive.discard(job)
            on_done(result)

        job.signals.done.connect(finish)
        self._pool.start(job)
