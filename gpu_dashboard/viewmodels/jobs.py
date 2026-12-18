"""VIEWMODEL helper: runs slow work (reading hardware, downloads) off the
main thread so the window never freezes. Shared by all ViewModels."""

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal


class _Signals(QObject):
    """Carries a job's result back to the main thread.

    A QRunnable can't send signals itself, so it holds one of these.
    Qt delivers a signal sent from a worker thread on the thread that
    owns the receiver, which is how the result reaches the window
    safely: widgets may only be touched from the main thread.
    """

    done = pyqtSignal(object)


class _Job(QRunnable):
    """One piece of slow work for the thread pool."""

    def __init__(self, work):
        """Remember the function to run.

        Arguments:
        work -- a function with no arguments
        """
        super().__init__()
        self.work = work
        self.signals = _Signals()

    def run(self):
        """Run the work; hand back its result or the error it raised."""
        try:
            result = self.work()
        # Any error is handed back like a result, so the ViewModel can
        # show it and log it; an error in a worker thread must never
        # crash the app.
        except Exception as error:
            result = error
        self.signals.done.emit(result)


class Background:
    """Runs `work` on a worker thread and `on_done` on the UI thread.

    on_done receives the work's result, or the Exception it raised.
    """

    def __init__(self):
        """Use the application's shared thread pool."""
        self._pool = QThreadPool.globalInstance()
        # Running jobs are kept here until they finish, so Python
        # doesn't delete them (and their signals) while they run.
        self._alive = set()

    def run(self, work, on_done):
        """Start slow work in the background.

        Arguments:
        work -- a function with no arguments; its return value is the
                result
        on_done -- called on the main thread with the result, or with
                   the Exception if `work` raised one
        """
        job = _Job(work)
        self._alive.add(job)

        # finished_job=job fixes the job at this moment; without it
        # every finish() would refer to the last job started.
        def finish(result, finished_job=job):
            """Forget the finished job and pass its result on.

            Arguments:
            result -- the work's result or Exception
            finished_job -- the job that finished
            """
            self._alive.discard(finished_job)
            on_done(result)

        job.signals.done.connect(finish)
        self._pool.start(job)
