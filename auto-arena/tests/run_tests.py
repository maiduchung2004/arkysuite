"""Run Auto Arena's isolated test suite."""

from pathlib import Path
import unittest


if __name__ == '__main__':
    tests = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent))
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
