"""Check that every name imported from homeassistant / freebox_api exists.

pyflakes cannot see missing names in external packages, and Home Assistant is
not installed on the development host: this script reads their sources.

    python3 tests/check_imports.py [HA_VERSION] [FREEBOX_API_DIR]

HA_VERSION defaults to the version of the running instance (``.HA_VERSION``
three folders up); FREEBOX_API_DIR is an unpacked freebox-api wheel (its
names are skipped when omitted). Run it from the integration folder. The exit
code is 1 when a name is missing.
"""

# ruff: noqa: T201 - command-line script: results go to stdout

from __future__ import annotations

import ast
from pathlib import Path
import re
import sys
import urllib.request

HA_VERSION_FILE = Path(__file__).resolve().parent.parent.parent.parent / ".HA_VERSION"
CHECKED_PACKAGES = ("homeassistant", "freebox_api")


def ha_version() -> str:
    """Version given on the command line, else the running instance's."""
    if len(sys.argv) > 1:
        return sys.argv[1]
    if HA_VERSION_FILE.exists():
        return HA_VERSION_FILE.read_text().strip()
    return "dev"


class Sources:
    """Source text of modules, from GitHub (HA) or a local folder (freebox_api)."""

    def __init__(self, version: str, freebox_api_dir: Path | None) -> None:
        """Set where sources come from."""
        self._ha_url = (
            f"https://raw.githubusercontent.com/home-assistant/core/{version}/"
        )
        self._fbx_dir = freebox_api_dir
        self._cache: dict[str, str | None] = {}

    def get(self, module: str) -> str | None:
        """Source of ``module``; "" when not checked, None when not found."""
        if module not in self._cache:
            self._cache[module] = self._load(module)
        return self._cache[module]

    def _load(self, module: str) -> str | None:
        rel = module.replace(".", "/")
        candidates = (f"{rel}.py", f"{rel}/__init__.py")
        if module.startswith("freebox_api"):
            if self._fbx_dir is None:
                return ""
            for candidate in candidates:
                path = self._fbx_dir / candidate
                if path.exists():
                    return path.read_text()
            return None
        for candidate in candidates:
            try:
                with urllib.request.urlopen(
                    self._ha_url + candidate, timeout=20
                ) as resp:
                    return resp.read().decode()
            except OSError:  # 404 or network error: try the next candidate
                continue
        return None


def is_defined(name: str, text: str) -> bool:
    """True when ``text`` defines, assigns or re-exports ``name``."""
    pattern = (
        rf"(^|\n)\s*(class|def|async def|type)\s+{name}\b"
        rf"|(^|\n)\s*{name}\s*[:=]"
        rf"|\bimport\b[^\n]*\b{name}\b"
        rf"|^\s+{name},?\s*$"
        rf"|\b{name}\s+as\s+{name}\b"
    )
    return re.search(pattern, text, re.MULTILINE) is not None


def check_file(path: Path, sources: Sources) -> int:
    """Print and count the missing names imported by ``path``."""
    missing = 0
    for node in ast.walk(ast.parse(path.read_text())):
        if not (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.level == 0
            and node.module.split(".")[0] in CHECKED_PACKAGES
        ):
            continue
        text = sources.get(node.module)
        for alias in node.names:
            submodule = f"{node.module}.{alias.name}"
            if text is None:
                if sources.get(submodule) is None:
                    print(f"{path}: module {node.module} not found")
                    missing += 1
            elif (
                text
                and not is_defined(alias.name, text)
                and sources.get(submodule) is None
            ):
                print(f"{path}: {submodule} NOT FOUND")
                missing += 1
    return missing


def main() -> int:
    """Check every module of the integration; return the exit code."""
    version = ha_version()
    fbx_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    sources = Sources(version, fbx_dir)
    missing = sum(
        check_file(path, sources)
        for path in sorted(
            [
                *Path().glob("*.py"),
                *Path("logic").glob("*.py"),
                *Path("box").glob("*.py"),
            ]
        )
    )
    print(f"Home Assistant {version}: {missing} missing name(s)")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
