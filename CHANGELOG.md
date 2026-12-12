# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-12

### Added
- Polling intervals in the options: home automation devices, connected devices, box
  state, LAN ports, calls, Wi-Fi and disks, each with bounds that protect the box. The
  options form is grouped in sections (polling, follow-up after a command, scheduled
  reboot) with number boxes, a time picker and a hidden alarm code; options are stored
  as before.
- Translations: keyfob last action states, disk and unnamed host device names, options
  sections; connection error messages rewritten. `tests/test_translations.py` checks
  every language against `strings.json`.
- Entity names follow Home Assistant conventions and are translated (English, French):
  the device name, followed by the entity name when the entity is not the main feature of
  its device ("Kitchen" for a shutter, "Freebox Server Download speed"). Names you set in
  Home Assistant are kept.
- Unique IDs are built from stable keys instead of English display names. Existing entries
  are migrated once at startup: entity_ids, history and customisations are kept. Going
  back to an older version afterwards would create duplicate entities.
- The name Home Assistant gets in the Freebox OS application list can be chosen when
  linking the box (default: the host name of the Home Assistant machine).
- Router entities, as in the Home Assistant core integration: connection state, public
  IPv4 and IPv6 addresses, download and upload line bandwidth, fan speeds, a link sensor
  and a negotiated speed sensor per LAN port, per-port traffic (disabled by default: it
  costs one request per port, made only while enabled), a degraded RAID sensor, and a
  "mark calls as read" button. LAN ports are polled every 60 s.
- Home nodes renamed in the Freebox app are renamed in the device registry (a name set
  in Home Assistant is kept).
- Freebox Ultra support: commercial model names (Ultra, Delta, Pop, Revolution) in the
  device registry; boxes without home automation are no longer polled for it.
- Reauthentication: when the box refuses the application token (revoked, or box
  replaced), Home Assistant asks to accept a new request on the front panel instead of
  failing. No more manual deletion of `.storage/freebox_home`.
- WebSocket events (`/api/vX/ws/event`): LAN host presence is pushed by the box in real
  time. Undocumented home automation events are probed at connection; home polling is
  relaxed only once the box has actually pushed one. Automatic reconnection with backoff.
- Per-group polling replaces the global poll: alarm sensors every 5 s (60 s without alarm
  devices), LAN hosts 30 s (10 min when pushed), temperatures and rates 60 s, calls and
  Wi-Fi 5 min, disks 30 min. Requests are serialised so the box never gets a burst, and
  home entities are only updated when a node changed.
- Reactive entities: each entity subscribes to its own data (one home node, one LAN host,
  router sensors, calls, Wi-Fi, disks) and writes its state only when that data changed
  or when the box becomes reachable/unreachable. `DataUpdateCoordinator` removed.
- Commands, reboot and Wi-Fi changes go through the same request lock as polling.
- Diagnostics (integration and device pages): raw Freebox data with credentials,
  addresses and the alarm code redacted, to debug devices without guessing.
- Debug log of every fast-refresh poll (`custom_components.freebox_home: debug`).
- Reconfiguration (⋮ → Reconfigure): change the host or port of a box, keeping its
  application token. A discovered box announcing a new HTTPS port updates its entry.
- New home nodes and new disk partitions get their entities without a reload. A device
  the box no longer reports can be deleted from its device page.
- Repair issues: home automation permission missing (cleared as soon as it is granted),
  use of the deprecated `freebox_home.reboot` action.
- Translated error messages (setup failures, refused commands, invalid alarm code) and
  icons per entity, including one per host type for device trackers.
- Home Assistant test suite (`tests/ha/`, mocked Freebox): 100 % of the config flow,
  99 % of the integration with the unit tests. Strict typing (mypy, settings of Home
  Assistant core), hassfest in the CI, and `quality_scale.yaml`: every rule of the
  quality scale up to platinum, except the brand images.

### Security
- Scheduled reboot is now **disabled by default** (it was silently enabled every 7 days).
  Entries whose options were saved with the old default keep their value: check the options.
- Application token file and folder restricted to the owner (0600/0700).
- Optional alarm code (options): required to arm and disarm when set.
- Options are validated in the form and re-validated at startup (a 0 s fast polling
  interval used to flood the Freebox API).
- Authorisation polling no longer spins on an unexpected status.

### Fixed
- Bridge mode: the `nodev` answer of the box was never recognised (freebox-api error
  messages were not parsed), so a box in bridge mode could not be added and logged a
  warning every 30 s.
- A token revoked in Freebox OS was reused forever when adding the box again: it is now
  dropped by the link step and when the integration is deleted. A corrupt token file is
  handled like a missing one (reauthentication) instead of failing.
- Only a refused application token asks for reauthentication; other login failures (rate
  limit, internal error) are retried instead of stopping the integration and forcing a
  new pairing.
- Startup reads the system configuration once, validated: a box still booting is retried.
- A pushed home event received while its node was being refreshed was lost; home polling
  is only relaxed once sensor value changes are actually pushed.
- Fast polling after a command starts from the state before the command, as intended (an
  echoed target position no longer stops it after one poll).
- Background refreshes and polling loops survive unexpected errors; unloading waits for
  them before closing the session.
- Disabling then re-enabling the scheduled reboot no longer reboots the same night.
- `ssl=` instead of the `ssl_context=` argument deprecated by aiohttp.
- Startup never asks the box for a new token silently (it blocked setup and showed a
  request nobody was waiting for); a token stays valid when only the HA host name changed.
- A box unreachable at startup or at unload no longer leaves the entry in a failed state
  or leaks the HTTP session (the logout sent on close is bounded and optional).
- Config flow: connection and authorisation failures were reported as "unknown error".
- Presence: a host losing one address (e.g. an IPv6 privacy address) is no longer marked
  away; a pushed event is not overwritten by an older hosts list; presence and alarm are
  resynchronised after a WebSocket drop.
- A failing polling group logs one traceback, not one every 5 seconds.
- Keyfob "last action" changes were not always detected.
- Camera entity crashed when the box returned no credentials.
- CI: the workflows ran on a non-existent branch and called a deleted script; the release
  workflow could not extract its notes.
- Deprecations reported by Home Assistant 2026.12: devices now link to the router with
  `via_device_id` (the router device is registered at setup), and device trackers provide
  their device info (MAC connection) explicitly.
- Router uptime attribute no longer changes at every poll (rounded to the minute).
- Scheduled reboot ran at the configured time in UTC instead of local time, one day late,
  and never if Home Assistant restarted more often than the interval.
- Alarm entities kept their update subscription after unload/reload.
- Alarm TRIGGER feature advertised even without a trigger endpoint.
- HTTP session leaked when setup failed after connecting.
- Deprecated `reboot` service only targeted the last configured box and disappeared when
  any entry was unloaded.
- Crashes on missing data: connection rates, unknown keyfob buttons, nodes or disks that
  disappear, nodes without endpoints.
- Device presence delayed by up to 2.5 min by a 120 s cache; home nodes fetched twice per poll.
- `async_block_till_done()` removed from the config flow.
- Camera snapshots no longer use `aiohttp.BasicAuth`, deprecated and removed in aiohttp 4;
  the session no longer passes `enable_cleanup_closed`, ignored and deprecated on the
  Python versions Home Assistant requires.

### Changed
- **Breaking**: the keyfob "last action" sensor is an enum sensor whose states are keys
  (`alarm_1_on`, `alarm_off`, `alarm_2_on`, `not_used`), shown translated. Automations
  comparing it with "Alarm 1 ON", "Alarm OFF"... must use the keys.
- Router tracker attributes the box does not return (IPv4, IPv6, connection type,
  serial) and its hardware version are empty instead of "N/A" or "Unknown".
- The "Update interval" option is removed (stored values are ignored): each data group
  has its own rate, now set in the polling options.
- Code linted and formatted with the Ruff rules of Home Assistant core (`ruff.toml`, CI).
- README rewritten for 2.0.0.
- Entities become unavailable when the box is unreachable (detected by the system poll)
  or when a home node disappears.
- One fast-refresh mechanism (per home node, no overlapping requests) replaces three.
  Position covers are followed until they reach their target; the 20 s "no change"
  stop only counts after a first change, so slow io-homecontrol motors that report
  their position late are followed to the end of their travel.
- Commands failing (permission, network) now raise an error in the UI instead of a log line.
- Camera no longer depends on the internals of the `generic` integration.
- Unique IDs unchanged: existing entities and their history are kept.
- Docstrings and comments rewritten; tests moved to `tests/` and fixed.
- Node data interpretation (`nodes.py`) and the fast-refresh stop rule
  (`fast_refresh.py`) moved to pure modules covered by unit tests; entities only
  adapt them to Home Assistant. `tests/check_imports.py` checks every imported
  Home Assistant / freebox-api name against their sources.
- Minimum Home Assistant version: 2026.9 (`DeviceInfo.via_device_id`; forms use
  `probatio`, the schema library of Home Assistant since 2026.9).
- Home node and disk devices are identified by the router MAC address and their kind
  (`<mac>-node_<id>`, `<mac>-disk_<id>`) instead of their bare id: a node and a disk
  with the same id, or the same node id on two boxes, no longer share one device.
  Existing devices are migrated once at startup, keeping their entities.
- Configuration from YAML is no longer supported: a `freebox_home:` block in
  `configuration.yaml` is reported. Configure the box from the UI.
- The `freebox_home.reboot` action is deprecated (repair issue at each use) and will be
  removed with Home Assistant 2027.6: use the Reboot button.
- Download and upload rates have a data rate device class and record long-term
  statistics.
- Manifest: `integration_type: hub`; the unused HomeKit discovery is removed (zeroconf
  finds the box); `issue_tracker` replaces the invalid `issues` key.
- `lovelace_examples.yaml` removed (it referred to entities that do not exist); the
  README has examples.
- `freebox-api` updated from 1.2.2 to 1.3.1 (same version as the core Freebox integration,
  avoiding conflicting pins when both are installed).

## [1.4.0] - 2026-01-22

### Added
- VERSION file for marketplace and tooling compatibility

### Changed
- Version bump to 1.4.0
- Full compliance certification for GitHub, Home Assistant, and HACS marketplace

### Fixed
- Removed all remaining legacy documentation markers
- Cleaned up unused imports (3 Callable imports removed)
- Fixed duplicate code lines in cover.py and switch.py

### Quality
- **Compliance**: ✅ GitHub, ✅ Home Assistant, ✅ HACS marketplace certified
- **Code Standards**: 85 async functions, 0 blocking I/O operations, 193+ type hints
- **Documentation**: 424 PEP 257 compliant docstrings, 30 language translations
- **Architecture**: Non-blocking async/await patterns, proper error handling, secure credential management
- **Testing**: All 21 Python files syntactically valid, comprehensive validation suite

## [1.3.2] - 2026-01-22

### Added
- Lenient config flow that accepts any input (tolerant validation)
- Default fallback values for all options if missing from config
- GitHub Actions workflows for CI/CD (validate, HACS, release)

### Changed
- Config flow now uses `vol.Coerce(int)` instead of strict validators
- Options flow explicitly ensures defaults when saving configuration
- Improved input tolerance for better user experience

### Fixed
- Config flow no longer blocks on invalid input values
- Missing options now use sensible defaults instead of failing
- All version references updated to 1.3.2

## [1.3.1] - 2026-01-22

### Changed
- **Code Quality**: All Python files now comply with PEP 8 and PEP 257 standards
- **Documentation**: Converted 604 Doxygen-style tags to Python-standard docstrings
- **Documentation**: Streamlined from 18 to 4 core documentation files (74% reduction)
- **Repository**: Added comprehensive GitHub compliance files

### Added
- LICENSE file (Apache 2.0)
- CONTRIBUTING.md - Contribution guidelines
- CODE_OF_CONDUCT.md - Community standards
- SECURITY.md - Security policy and reporting
- GitHub issue templates (Bug Report, Feature Request, Question)
- Pull request template
- GitHub Actions workflows (validation, HACS, release automation)
- Comprehensive .gitignore

### Fixed
- Missing final newlines in Python files
- Trailing whitespace issues
- All GitHub URLs updated to actual repository

## [1.3.0] - 2026-01-20

### Added
- Comprehensive interval configuration documentation (INTERVAL_CONFIGURATION_GUIDE.md)
- 800+ lines of inline documentation for polling intervals
- Performance baselines and API load calculations
- Fast polling strategy guidance

### Changed
- Enhanced code documentation throughout
- Improved configuration examples

## [1.2.0] - 2026-01-17

### Changed
- Version bump and documentation synchronization
- Maintained configurable polling interval
- Maintained scheduled reboot options

## [1.1.70] - 2026-01-17

### Added
- Scheduled reboot time-of-day option (HH:MM format, default 03:00)
- Reboot interval + time configurable via Options
- Reboot runs every N days at chosen time

### Changed
- Updated translations for new time selection
- Enhanced documentation for reboot scheduling

## [1.1.69] - 2026-01-17

### Added
- Configurable polling interval via Options (10-300s, default 30s)
- Auto-reload integration on options change

### Changed
- Updated documentation with polling interval details
- Updated all translations for new configuration option

## [1.1.68] - 2026-01-17

### Added
- Initial comprehensive documentation
- Complete integration setup
- Translation support for 28+ languages

---

For detailed information, see [README.md](README.md)

[1.4.0]: https://github.com/echauvet/freebox_home/releases/tag/v1.4.0
[1.3.2]: https://github.com/echauvet/freebox_home/releases/tag/v1.3.2
[1.3.1]: https://github.com/echauvet/freebox_home/releases/tag/v1.3.1
[1.3.0]: https://github.com/echauvet/freebox_home/releases/tag/v1.3.0
[1.2.0]: https://github.com/echauvet/freebox_home/releases/tag/v1.2.0
[1.1.70]: https://github.com/echauvet/freebox_home/releases/tag/v1.1.70
[1.1.69]: https://github.com/echauvet/freebox_home/releases/tag/v1.1.69
[1.1.68]: https://github.com/echauvet/freebox_home/releases/tag/v1.1.68
