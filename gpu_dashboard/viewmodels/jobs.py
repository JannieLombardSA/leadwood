"""VIEWMODEL helper: runs slow work (reading hardware, downloads) off the
main thread so the window never freezes. Shared by all ViewModels."""

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal


class _Signals(QObject):
    """Carries a job's result back to the main thread."""

    done = pyqtSignal(object)


class _Job(QRunnable):
    """One piece of slow work for the thread pool."""

    def __init__(self, work):
        """Remember the function to run."""
        super().__init__()
        self.work = work
        self.signals = _Signals()

    def run(self):
        """Run the work; hand back its result or the error it raised."""
        try:
            result = self.work()
        except Exception as error:      # reported, never a crash
            result = error
        self.signals.done.emit(result)


class Background:
    """Runs `work` on a worker thread and `on_done` on the UI thread.

    on_done receives the work's result, or the Exception it raised.
    """

    def __init__(self):
        """Use the application's shared thread pool."""
        self._pool = QThreadPool.globalInstance()
        self._alive = set()

    def run(self, work, on_done):
        """Start `work`; call `on_done` with its result when finished."""
        job = _Job(work)
        self._alive.add(job)

        def finish(result, finished_job=job):
            """Forget the finished job and pass its result on."""
            self._alive.discard(finished_job)
            on_done(result)

        job.signals.done.connect(finish)
        self._pool.start(job)
