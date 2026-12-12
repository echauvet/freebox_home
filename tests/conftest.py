"""Expose the integration's pure modules as the ``freebox_home`` package.

The package is registered without running its ``__init__.py`` (which needs
Home Assistant), so only HA-free modules can be imported in tests:
``validation``, ``utilities``, ``nodes`` and ``fast_refresh``.
"""

from pathlib import Path
import sys
import types

_PACKAGE_DIR = Path(__file__).resolve().parent.parent

if "freebox_home" not in sys.modules:
    package = types.ModuleType("freebox_home")
    package.__path__ = [str(_PACKAGE_DIR)]
    sys.modules["freebox_home"] = package
