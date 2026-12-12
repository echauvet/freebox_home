"""Consistency of the translations (strings.json and translations/*.json).

``strings.json`` is the source; ``translations/en.json`` is what Home Assistant
loads for English. The maintained languages (``COMPLETE``) have exactly the
keys of the source. The others, inherited from the core integration, may be
partial (Home Assistant shows English for a missing text) but have no key the
source lacks. Every text keeps the ``{placeholders}`` of its source text.
"""

import json
from pathlib import Path
import re
from typing import Any

from freebox_home.logic.nodes import KEYFOB_BUTTONS
from freebox_home.logic.validation import POLLING_OPTIONS
import pytest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "strings.json"
LANGUAGES = sorted((ROOT / "translations").glob("*.json"))
COMPLETE = ("en", "fr")
# Reference to a text shared by Home Assistant ("[%key:common::...%]")
REFERENCE = re.compile(r"^\[%key:[a-z0-9_:]+%\]$")
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _texts(tree: Any, prefix: str = "") -> dict[str, str]:
    """Every text of a translation tree, by its dotted path."""
    if isinstance(tree, dict):
        texts: dict[str, str] = {}
        for key, value in tree.items():
            texts |= _texts(value, f"{prefix}.{key}" if prefix else key)
        return texts
    assert isinstance(tree, str), f"{prefix}: not a text"
    return {prefix: tree}


def test_complete_languages_present():
    assert {path.stem for path in LANGUAGES} >= set(COMPLETE)


@pytest.mark.parametrize("language", COMPLETE)
def test_complete_languages_have_every_key(language: str):
    source = _texts(_load(SOURCE))
    texts = _texts(_load(ROOT / "translations" / f"{language}.json"))
    assert sorted(source.keys() - texts.keys()) == []


@pytest.mark.parametrize("path", LANGUAGES, ids=lambda path: path.stem)
def test_no_obsolete_key(path: Path):
    source, language = _texts(_load(SOURCE)), _texts(_load(path))
    assert sorted(language.keys() - source.keys()) == []


@pytest.mark.parametrize("path", LANGUAGES, ids=lambda path: path.stem)
def test_same_placeholders_as_source(path: Path):
    language = _texts(_load(path))
    for key, text in _texts(_load(SOURCE)).items():
        if REFERENCE.match(text) or key not in language:
            continue
        assert set(PLACEHOLDER.findall(language[key])) == set(
            PLACEHOLDER.findall(text)
        ), key


@pytest.mark.parametrize("path", LANGUAGES, ids=lambda path: path.stem)
def test_no_reference_in_translations(path: Path):
    # Home Assistant resolves the references of strings.json for core
    # integrations only: a custom integration must ship the text itself.
    for key, text in _texts(_load(path)).items():
        assert not REFERENCE.match(text), key


def test_keyfob_states_translated():
    states = _load(SOURCE)["entity"]["sensor"]["last_action"]["state"]
    assert set(states) == set(KEYFOB_BUTTONS)


def test_polling_options_translated():
    polling = _load(SOURCE)["options"]["step"]["init"]["sections"]["polling"]
    assert set(polling["data"]) == set(POLLING_OPTIONS)
    assert set(polling["data_description"]) == set(POLLING_OPTIONS)
