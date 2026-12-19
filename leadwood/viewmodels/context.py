"""VIEWMODEL: everything the ViewModels share, built once at start-up.

Passing one context object keeps every constructor short and lets the
tests and previews swap any part for a stand-in.
"""

from dataclasses import dataclass
from typing import Callable

from ..models.app_update import managed_install_dir
from ..models.system import prime_mode, secure_boot_state


@dataclass
class AppContext:
    """The shared services and models the ViewModels use."""

    words: object         # the Words service
    settings: object      # the Settings service
    os_info: object       # the OsInfo of this computer
    gpu_service: object   # the GpuService that reads the cards
    backends: dict        # {"nvidia": backend, "mesa": backend}
    # The parts below are functions, so tests and previews can pass
    # pretend ones instead of asking GitHub or the firmware.
    fetch_release: Callable = None          # None: ask GitHub
    install_dir: Callable = managed_install_dir
    secure_boot: Callable = secure_boot_state
    hybrid_mode: Callable = prime_mode
