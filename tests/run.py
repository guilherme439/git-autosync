#!/usr/bin/env python3
"""Runs the tests:

    tests/run.py              settings, and the scripts against throwaway repos
    tests/run.py --systemd    also the real units, in your user session
"""

import os
import sys
import unittest
from pathlib import Path


def main():
    if "--systemd" in sys.argv[1:]:
        os.environ["GIT_AUTOSYNC_SYSTEMD_TESTS"] = "1"
    tests = Path(__file__).resolve().parent
    sys.path.insert(0, str(tests))
    suite = unittest.defaultTestLoader.discover(str(tests), top_level_dir=str(tests))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
