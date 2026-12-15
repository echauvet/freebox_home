"""Expose the integration as the ``freebox_home`` package, without running it.

The package is registered without running its ``__init__.py`` (which needs
Home Assistant), so only the modules without Home Assistant can be imported
in these tests: ``freebox_home.logic.<module>`` and ``freebox_home.api``.
"""

from pathlib import Path
import sys
import types

_PACKAGE_DIR = Path(__file__).resolve().parent.parent

if "freebox_home" not in sys.modules:
    package = types.ModuleType("freebox_home")
    package.__path__ = [str(_PACKAGE_DIR)]
    sys.modules["freebox_home"] = package
