# Contributing to Freebox Home Integration

Thank you for your interest in contributing to the Freebox Home integration for Home Assistant! 🎉

## 🌟 How to Contribute

There are many ways to contribute:
- 🐛 Report bugs
- 💡 Suggest new features
- 📝 Improve documentation
- 🔧 Submit code changes
- 🌍 Add or improve translations
- 🧪 Help with testing

## 📋 Before You Start

1. **Check existing issues** - Someone might already be working on it
2. **Discuss major changes** - Open an issue first for significant modifications
3. **Follow code standards** - `ruff check` and `ruff format` must pass
4. **Test your changes** - Ensure everything works as expected

## 🐛 Reporting Bugs

When reporting bugs, please include:

- **Home Assistant version**: e.g., 2026.12.2
- **Integration version**: e.g., 3.0.0
- **Freebox model**: Ultra, Delta, Pop, Revolution
- **Description**: Clear description of the issue
- **Steps to reproduce**: How to trigger the bug
- **Expected behavior**: What should happen
- **Actual behavior**: What actually happens
- **Logs**: Relevant logs from Home Assistant (Settings → System → Logs)

## 💡 Suggesting Features

Feature requests are welcome! Please provide:

- **Use case**: Why is this feature needed?
- **Description**: What should the feature do?
- **Examples**: How would it work?
- **Alternatives**: Other solutions you've considered

## 🔧 Development Setup

### 1. Fork and Clone

```bash
# Fork the repository on GitHub, then:
git clone https://github.com/YOUR_USERNAME/freebox_home.git
cd freebox_home
```

### 2. Create Development Environment

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Pure-module tests and linting only (Home Assistant not needed)
pip install pytest ruff

# Full checks: Home Assistant test harness (Python 3.14), coverage, mypy
pip install pytest-homeassistant-custom-component pytest-timeout PyTurboJPEG mypy
```

### 3. Create a Branch

```bash
# Create a feature branch
git checkout -b feature/your-feature-name

# Or for bug fixes
git checkout -b fix/bug-description
```

## 📝 Code Standards

### Python Style Guide

- **Ruff**: the rules of Home Assistant core (`ruff.toml`), formatted with `ruff format`
- **Docstrings**: every module, class and public function (Google style, below)
- **Type hints**: on every function signature
- **Comments**: say *why*, not *what*; no commented-out code

### Docstring Format

```python
def example_function(param1: str, param2: int) -> bool:
    """Brief description of the function.
    
    Longer description if needed, explaining the purpose
    and behavior of the function.
    
    Args:
        param1: Description of param1
        param2: Description of param2
    
    Returns:
        Description of return value
    
    Raises:
        ValueError: When param2 is negative
    """
    pass
```

### Code Quality Checks

```bash
# Lint and format with the Ruff rules of Home Assistant core (ruff.toml)
ruff check .
ruff format .

# Strict typing, with the settings of Home Assistant core (mypy.ini). mypy
# needs the package path: run it from a folder holding
# custom_components/freebox_home (a symlink to this repository will do).
mypy --config-file custom_components/freebox_home/mypy.ini \
    --exclude 'freebox_home/tests/' -p custom_components.freebox_home
```

The integration follows the Home Assistant
[quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
up to platinum: `quality_scale.yaml` gives the status of each rule. Keep it
true when you change something (a new action needs an exception translation,
a new entity a translation key and an icon, and so on).

## 🏗️ Architecture

Four levels, from Home Assistant down to pure code:

```
freebox_home/
├── __init__.py, config_flow.py, diagnostics.py   setup, flows, diagnostics
├── entity.py, sensor.py, cover.py, …             platforms (must stay at the top)
├── const.py
├── box/       everything that talks to the box (one session, one request lock)
├── api/       the Freebox OS API client, built in (no freebox-api dependency)
└── logic/     pure decisions, unit tested without Home Assistant
```

Each folder has its own README listing its files:
[`box/`](box/README.md), [`api/`](api/README.md) and [`logic/`](logic/README.md).

### Where to look

| You want to… | Look in |
|---|---|
| Fix an entity (name, state, attributes) | its platform (`sensor.py`, `cover.py`, `alarm_control_panel.py`…), descriptions in `const.py` |
| Change what a shutter, opener or alarm command sends | the platform, then `box/home.py` (`async_set_endpoint`, fast refresh) |
| Understand how a node's JSON is read | `logic/nodes.py` |
| Change how often something is read | `logic/polling.py` (constants), options in `logic/validation.py` |
| Follow a request that fails or a box that stops answering | `box/router.py` (availability section), `api/access.py` (login, errors) |
| Call a new Freebox OS endpoint | `api/endpoints.py` (one method per request), its row in `tests/test_api.py` |
| Token, login, application authorization | `api/client.py`, `api/access.py`; token location in `box/connect.py` |
| Change the WebSocket (pushed events) | `box/events.py`, message kinds in `logic/polling.py` |
| Add an optional feature (new API group) | `box/features.py`, its JSON readers in `logic/features.py` |
| io-homecontrol hangs and automatic reboots | `box/home.py` (io-homecontrol section), rules in `logic/health.py` |
| Setup, reload, removal, scheduled reboot | `__init__.py` |
| Configuration, options, reauthentication | `config_flow.py`, texts in `strings.json` and `translations/` |
| Diagnostics | `diagnostics.py` |
| Tests | `tests/` for `logic/` (`test_<module>.py`; options in `test_options.py`, translations in `test_translations.py`), `tests/ha/` for the rest (`test_<module>.py`; platforms in `test_entities.py` and `test_sensor.py`) |

Modules under `box/` import the rest of the integration absolutely
(`custom_components.freebox_home.const`): Home Assistant's ruff rules forbid
relative imports from a parent package.

Rule: put any logic that reads Freebox data in a pure module and test it;
platforms should only map its result to Home Assistant properties.
Unique IDs are built from description keys: never change a key (existing
entities and history depend on it). Device identifiers embed the router MAC
(`<mac>-node_<id>`, `<mac>-disk_<id>`, see `logic/utilities.py`). A change to either
needs an entry migration in `async_migrate_entry` (`__init__.py`) and a new
config entry minor version (`CONFIG_ENTRY_MINOR_VERSION` in `const.py`); entries
of 1.x (minor version below 4) are refused, not migrated. Entity names come
from `translation_key` in `translations/*.json` (keep `strings.json` in sync
with `en.json`).

## 🧪 Testing

### Run Existing Tests

```bash
# Unit tests of the pure modules and of the Freebox API client against a fake
# box (no Home Assistant, no Freebox needed)
cd tests && python -m pytest

# Home Assistant tests: config flow, setup, legacy entries, every platform, router,
# WebSocket listener, diagnostics; the Freebox is mocked (tests/ha/conftest.py)
cd tests/ha && python -m pytest

# Both suites with coverage; fails below 100 % (run from the repository root)
tests/coverage.sh

# Check that every imported Home Assistant name exists in a given Home
# Assistant version (run from the repository root)
python3 tests/check_imports.py 2026.12.2
```

hassfest (the manifest, translations, icons and services validator of Home
Assistant) runs in the CI. Then test on a real box: copy the integration to
`config/custom_components/freebox_home`, restart Home Assistant and check the
logs.

### Write Tests

- Pure logic (anything reading Freebox data): a test in `tests/`.
- Behaviour in Home Assistant: a test in `tests/ha/`, using the `mock_api` and
  `init_integration` fixtures; `async_poll` runs polling groups on demand.
- Coverage stays at 100 %: test every new line (`raise NotImplementedError`
  placeholders excepted).

## 🌍 Translation

Every text shown to users goes through the Home Assistant translations: entity
and device names (`translation_key`), states of enum sensors, options and
config flow forms, errors raised by actions, repair issues and services. The
code never builds a user-visible sentence: it returns keys (for instance the
keyfob buttons, `alarm_1_on`...) or `None` for unknown values, which Home
Assistant shows in the user's language. Log messages stay in English.

- `strings.json` is the source, in English. `translations/en.json` is what
  Home Assistant loads for English: keep both in sync, with the texts written
  out (custom integrations cannot use the `[%key:...%]` references of
  `strings.json`).
- English and French are complete. The other languages, inherited from the
  core integration, are partial: Home Assistant shows English for a missing
  text.
- `tests/test_translations.py` checks that the complete languages have every
  key of `strings.json`, that no language has a key `strings.json` lacks, and
  that every text keeps the `{placeholders}` of its source text.

To add or complete a language:

1. Copy `translations/en.json` to `translations/<code>.json` (the Home
   Assistant language code: `de`, `pt-BR`, `zh-Hant`...), or open the existing
   file.
2. Translate the texts; keep the keys and the `{placeholders}` unchanged.
3. To maintain it as complete, add its code to `COMPLETE` in
   `tests/test_translations.py`.
4. Run `cd tests && python -m pytest test_translations.py`, then submit a pull
   request.

When you add a text to `strings.json`, add it to `en.json` and `fr.json` in the
same change: the tests fail otherwise.

## 📤 Submitting Changes

### Commit Messages

Use clear, descriptive commit messages:

```bash
# Good examples
git commit -m "Add support for doorbell notifications"
git commit -m "Fix camera snapshot timeout issue"
git commit -m "Update French translations"

# Format: <type>: <description>
# Types: feat, fix, docs, style, refactor, test, chore
```

### Create Pull Request

1. **Push your branch**:
   ```bash
   git push origin feature/your-feature-name
   ```

2. **Open Pull Request on GitHub**
   - Provide clear title and description
   - Reference related issues (e.g., "Fixes #123")
   - Explain what changed and why
   - Include screenshots for UI changes

3. **Respond to feedback**
   - Address review comments
   - Make requested changes
   - Keep discussion constructive

## ✅ Pull Request Checklist

Before submitting, ensure:

- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] mypy passes (strict)
- [ ] `tests/coverage.sh` passes (coverage 100 %)
- [ ] `quality_scale.yaml` is still true
- [ ] New features have tests
- [ ] Documentation updated (README, docstrings)
- [ ] Commit messages are clear
- [ ] No unnecessary files committed
- [ ] Branch is up to date with main

## 🔍 Code Review Process

1. **Automated checks** - GitHub Actions run tests
2. **Maintainer review** - Code quality and functionality
3. **Feedback** - Suggestions for improvements
4. **Approval** - Once everything looks good
5. **Merge** - Changes merged into main branch

## 📚 Resources

- **Home Assistant Development**: https://developers.home-assistant.io/
- **Home Assistant Architecture**: https://developers.home-assistant.io/docs/architecture_index
- **Python Style Guide (PEP 8)**: https://pep8.org/
- **Docstring Guide (PEP 257)**: https://peps.python.org/pep-0257/
- **Freebox API Documentation**: https://dev.freebox.fr/sdk/os/

## 💬 Communication

- **GitHub Issues**: Bug reports and feature requests
- **GitHub Discussions**: General questions and ideas
- **Pull Requests**: Code review and collaboration

## 📜 Code of Conduct

This project follows a code of conduct to ensure a welcoming environment:

- **Be respectful** - Treat everyone with respect
- **Be constructive** - Provide helpful feedback
- **Be patient** - Remember maintainers are volunteers
- **Be inclusive** - Welcome diverse perspectives

Unacceptable behavior includes:
- Harassment or discriminatory comments
- Personal attacks or insults
- Spam or off-topic content
- Sharing private information without permission

## 🙏 Recognition

Contributors are recognized in:
- Git commit history
- Release notes for significant contributions
- Project acknowledgments

## ❓ Questions?

Not sure about something? Don't hesitate to:
- Open an issue with your question
- Start a discussion on GitHub
- Check existing documentation

## 🎉 Thank You!

Every contribution, no matter how small, helps improve this project. Thank you for taking the time to contribute!

---

**Happy coding!** 🚀

*This project is licensed under the Apache License 2.0 - see [LICENSE](LICENSE)*
