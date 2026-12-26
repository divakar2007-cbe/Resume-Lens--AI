"""Simulate Windows Application Control blocking scikit-learn native modules.

Windows reports a blocked extension module as::

    ImportError: DLL load failed while importing _liblinear: An Application
    Control policy has blocked this file.

``install_block(mode)`` makes imports of the chosen modules raise exactly that
error, so the app's behaviour under the policy can be tested on any OS.

Modes:
  ``liblinear``  only scikit-learn's SVM/linear-model natives (your failure)
  ``all``        every scikit-learn / scipy import fails (worst case)
"""
import importlib.abc
import sys

_LIBLINEAR = ("sklearn.svm._liblinear", "sklearn.svm._libsvm",
              "sklearn.svm._libsvm_sparse", "sklearn.svm._newrand")


class _BlockingFinder(importlib.abc.MetaPathFinder):
    def __init__(self, exact, prefixes):
        self.exact, self.prefixes = set(exact), tuple(prefixes)

    def find_spec(self, fullname, path=None, target=None):
        if fullname in self.exact or fullname.startswith(self.prefixes):
            leaf = fullname.rsplit(".", 1)[-1]
            raise ImportError(f"DLL load failed while importing {leaf}: "
                              "An Application Control policy has blocked this file.")
        return None


def install_block(mode="liblinear"):
    if mode == "all":
        finder = _BlockingFinder((), ("sklearn", "scipy"))
    elif mode == "liblinear":
        finder = _BlockingFinder(_LIBLINEAR, ())
    else:
        raise ValueError(f"unknown mode {mode!r}")
    for name in [m for m in sys.modules if m.split(".")[0] in ("sklearn", "scipy")]:
        del sys.modules[name]          # force a fresh import under the block
    sys.meta_path.insert(0, finder)
    return finder
