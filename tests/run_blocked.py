"""Run the whole test suite while scikit-learn native modules are blocked.

    python tests/run_blocked.py liblinear   # your Windows failure (_liblinear blocked)
    python tests/run_blocked.py all         # worst case: scikit-learn and scipy unusable
"""
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.blocked_native import install_block  # noqa: E402

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "liblinear"
    os.environ["RESUME_ANALYZER_BLOCKED_RUN"] = mode      # stops the suite re-running itself
    install_block(mode)
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
