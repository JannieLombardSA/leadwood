"""Tests for GPU Dashboard updating itself."""

import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models import app_update

BASE = "https://example.invalid/"


class FakeDownloader:
    """Serves fixed bytes for fixed addresses."""

    def __init__(self, files):
        """Set up the pretend downloads.

        Arguments:
        files -- {url: bytes}
        """
        self.files = files

    def get(self, url, timeout=0):
        """Answer a download, as Downloader.get would.

        Arguments:
        url -- the address
        timeout -- ignored

        Returns:
        The bytes for that address.
        """
        return self.files[url]


def make_release(version, damaged=False):
    """Build a small pretend release.

    Arguments:
    version -- its version, e.g. "9.9.9"
    damaged -- True publishes a wrong checksum, to test that the
               download is refused

    Returns:
    (the Release, a FakeDownloader serving its files).
    """
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        data = f'__version__ = "{version}"\n'.encode()
        info = tarfile.TarInfo(
            f"gpu-dashboard-{version}/gpu_dashboard/__init__.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    tarball = buffer.getvalue()
    name = f"gpu-dashboard-{version}.tar.gz"
    digest = hashlib.sha256(b"x" if damaged else tarball).hexdigest()
    files = {BASE + "tar": tarball,
             BASE + "sums": f"{digest}  {name}\n".encode()}
    release = app_update.Release(version, "notes", BASE, name,
                                 BASE + "tar", BASE + "sums")
    return release, FakeDownloader(files)


def installed_copy(folder, version):
    """Create a pretend installed copy.

    Arguments:
    folder -- the install folder
    version -- the version it holds

    Returns:
    The path of its __init__.py.
    """
    package = Path(folder) / "gpu_dashboard"
    package.mkdir()
    (package / "__init__.py").write_text(f'__version__ = "{version}"\n')
    return package / "__init__.py"


class AppUpdateTests(unittest.TestCase):
    """Checking, verifying and installing new versions."""

    def test_versions(self):
        """Version numbers compare as numbers, not text."""
        self.assertTrue(app_update.is_newer("v0.10.0", "0.9.9"))
        self.assertFalse(app_update.is_newer("0.3.0", "0.3.0"))

    def test_release_needs_both_files(self):
        """A release without SHA256SUMS is ignored."""
        data = {"tag_name": "v0.4.0", "assets": [
            {"name": "gpu-dashboard-0.4.0.tar.gz",
             "browser_download_url": "t"},
            {"name": "SHA256SUMS", "browser_download_url": "s"}]}
        self.assertEqual(app_update.parse_release(data).version, "0.4.0")
        data["assets"].pop()
        self.assertIsNone(app_update.parse_release(data))

    def test_install_swaps_in_new_version(self):
        """A good download replaces the installed copy."""
        with tempfile.TemporaryDirectory() as folder:
            init = installed_copy(folder, "0.3.0")
            release, downloader = make_release("0.4.0")
            app_update.install_release(release, Path(folder), downloader)
            self.assertIn("0.4.0", init.read_text())
            self.assertFalse((Path(folder) / "gpu_dashboard.old").exists())

    def test_damaged_download_changes_nothing(self):
        """A checksum mismatch is refused and nothing changes."""
        with tempfile.TemporaryDirectory() as folder:
            init = installed_copy(folder, "0.3.0")
            release, downloader = make_release("0.4.0", damaged=True)
            with self.assertRaises(app_update.UpdateError) as raised:
                app_update.install_release(release, Path(folder),
                                           downloader)
            self.assertEqual(raised.exception.key,
                             "app_update.error.damaged")
            self.assertIn("0.3.0", init.read_text())

    def test_only_installed_copies_update_themselves(self):
        """Only a copy made by install.sh may replace itself."""
        with tempfile.TemporaryDirectory() as folder:
            init = installed_copy(folder, "0.3.0")
            self.assertIsNone(app_update.managed_install_dir(str(init)))
            (Path(folder) / app_update.INSTALL_MARKER).touch()
            self.assertEqual(app_update.managed_install_dir(str(init)),
                             Path(folder).resolve())


if __name__ == "__main__":
    unittest.main()


class LimitedDownloader:
    """Pretends GitHub's API is limiting requests."""

    def __init__(self, page):
        """Set up the pretend answers.

        Arguments:
        page -- the address the latest-release page redirects to
        """
        self.page = page

    def get(self, url, timeout=0):
        """Refuse every API request, as GitHub does when limiting.

        Arguments:
        url -- the address
        timeout -- ignored

        Raises HTTPError 403.
        """
        raise app_update.urllib.error.HTTPError(
            url, 403, "rate limit exceeded", {}, None)

    def final_address(self, url, timeout=0):
        """Answer where the latest-release page leads.

        Arguments:
        url -- the address
        timeout -- ignored

        Returns:
        The redirected address.
        """
        return self.page


class RateLimitTests(unittest.TestCase):
    """The update check when GitHub's API limits requests."""

    def test_release_found_through_its_page(self):
        """The version and download addresses come from the page."""
        repo = "owner/app"
        page = "https://github.com/owner/app/releases/tag/v1.2.3"
        release = app_update.fetch_latest(repo, LimitedDownloader(page))
        self.assertEqual(release.version, "1.2.3")
        self.assertEqual(release.tarball_name, "gpu-dashboard-1.2.3.tar.gz")
        self.assertEqual(
            release.checksums_url,
            "https://github.com/owner/app/releases/download/v1.2.3/"
            "SHA256SUMS")

    def test_unexpected_page_gives_no_release(self):
        """A page that names no version offers no update."""
        downloader = LimitedDownloader("https://github.com/login")
        self.assertIsNone(app_update.fetch_latest("owner/app", downloader))
