"""Runs the coding-standard checks as part of the test suite."""

import importlib.util
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "check_standard.py"


def load_tool():
    """Load tools/check_standard.py (it isn't part of the package).

    Returns:
    The loaded module.
    """
    spec = importlib.util.spec_from_file_location("check_standard", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StandardTests(unittest.TestCase):
    """The code meets the coding standard."""

    def test_code_meets_the_standard(self):
        """No problems are found by tools/check_standard.py."""
        problems = load_tool().run_checks()
        self.assertEqual(problems, [], "\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
