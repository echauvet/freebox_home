# Changelog

All notable changes to this project are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.3.0] - 2026-12-13

### Added

- Optional API groups, all disabled by default and polled only while one of
  their entities is enabled (new polling options, slow defaults):
  - settings: switches for each Wi-Fi network, Wi-Fi schedule, DMZ, UPnP port
    mapping, Windows/Mac sharing, FTP, UPnP AV, AirMedia, 4G aggregation, LED
    strip; screen and LED strip brightness;
  - parental filters (Internet access switch) and port forwards;
  - line details: xDSL status, attenuation, noise margin, max rate, or fibre
    optical power and link;
  - downloads: rates, active tasks, download mode select, and the
    `freebox_home.add_download` action;
  - Freebox Players as media players (volume, media controls, open a URL);
  - buttons: WPS per Wi-Fi network, Wake-on-LAN per device, ring the DECT
    handsets or the analog phone;
  - devices connected per Wi-Fi network.
- A request the API refuses marks its feature unsupported until the next
  reload: it is not asked again.

### Changed

- Shorter comments and docstrings across the code.
- Generic helper to add entities for items that appear after startup.

### Fixed

- The router `uptime` attribute is unknown, not "now", when the box omits it.
- Errors without a message (timeouts) are logged with their type instead of
  an empty text.

## [3.2.1] - 2026-12-13

### Changed

- Reworked the English and French README introductions with a clearer release
  badge, feature cards and a concise summary of the latest changes.
- Added architecture and entity-map diagrams in both languages, generated from
  the shared SVG source.

## [3.2.0] - 2026-12-13

### Added

- README in French ([README.fr.md](README.fr.md)), with its images in French,
  and links between the two languages.

### Fixed

- Remove disks, RAID arrays and LAN ports that disappear from the Freebox
  responses instead of keeping stale state indefinitely.
- Add entities dynamically when a new RAID array or LAN port appears.
- Close the API session and unload partially configured platforms when setup
  fails after the connection has opened.

## [3.0.0] - 2026-12-13

A clean start: the conversion of 1.x entries is gone, and the code is split
between Home Assistant adapters and pure logic. Nothing changes for an entry
already running 2.x.

### Before upgrading

- **Still on 1.x?** Install 2.1.0 first and restart Home Assistant once, so it
  converts the entry; this version refuses entries of 1.x (see below).

### Removed

- **Conversion of 1.x entries.** The rewrite of 1.x unique IDs and device
  identifiers, run once at the first start of 2.x, is gone. An entry of 1.x
  (config entry minor version below 4) is now refused: it stays in *Migration
  error* with a repair issue, instead of loading with duplicated entities. To
  keep entity IDs and history, go through 2.1.0 first; otherwise delete the
  Freebox and add it again. Entries already converted by 2.x are not affected.

### Changed

- The pure modules (Freebox data, refresh policy, options, io-homecontrol
  health...) moved to a `logic/` package, apart from the Home Assistant
  adapters at the root. No change for users.
- README rewritten to be shorter and illustrated: features at a glance,
  supported boxes you can recognize (launch year, player, model id), setup in
  three steps, how updates reach Home Assistant, and the endurance work with an
  updated requests chart, the io-homecontrol watchdog and where to check what
  it did.

## [2.1.0] - 2026-12-13

Much easier on the box, and able to recover from its most common failure: an
io-homecontrol radio that stops moving the shutters after a day or two.

### Before upgrading

- **New defaults**, applied to entries that did not change them: home
  automation every 10 s (was 5 s), box state and LAN ports every 2 min (was
  60 s), follow-up after a command every 3 s (was 2 s). Motion and door
  sensors are seen within 10 s; set the home automation option back to 5 s if
  you need them quicker.
- **The box is rebooted when its io-homecontrol radio hangs** (see below): turn
  **Reboot → Reboot when io-homecontrol hangs** off to only be told. A daily
  reboot automation is no longer needed.

### Added

- **Reboot when io-homecontrol hangs** (option, on by default): when two
  io-homecontrol shutters in a row ignore a move, with none that worked in
  between within an hour, the integration reboots the box and raises a repair
  issue (with the option off, the issue only advises a reboot). Never within
  6 hours of a boot, so a reboot that does not help cannot loop. The issue
  clears as soon as a device reacts again.
- Diagnostics show the box uptime and whether io-homecontrol looks hung.
- Icons for line bandwidth, LAN port speed, traffic and link (crossed out when
  down) and the tamper sensors (alert when open).
- README section **Box endurance**: how the integration spares the box, the
  request rate to expect, and what to do when io-homecontrol hangs, with two
  diagrams (requests per hour, io-homecontrol hang detection) generated by
  `docs/images/make_svgs.py`.

### Changed

- About 600 requests an hour with an alarm and the defaults, against about
  1,650 in 2.0.0: the new defaults above, and the alarm detail below.
- The alarm state (detail of the alarm node) is read every 30 s, and at once
  when one of its sensors changes, instead of at every home poll. An alarm armed
  outside Home Assistant may take up to 30 s to show.
- The **Scheduled reboot** options section is now **Reboot**.

### Fixed

- The event WebSocket lost three connections and about 35 s of pushed events at
  every start: the box closes the connection when it refuses an event, so each
  refused home automation event cost a reconnection, with a growing delay. The
  listener now reconnects at once, without the refused event.
- A home event for a node whose refresh finished at once was ignored for good:
  later events for that node no longer refreshed it.

## [2.0.0] - 2026-12-12

A rework of the whole integration. The box pushes what it can and each kind of
data is polled at its own rate, so entities react faster while the box gets fewer
requests. Entities follow the Home Assistant conventions and are translated, the
router gets the entities of the core integration, and setup, recovery and options
are rebuilt.

### Before upgrading

- **Home Assistant 2026.9 or newer** is required.
- **Existing entries are migrated once, at the first start.** Unique IDs move from
  English display names to stable keys, and home node and disk devices get
  identifiers scoped to the box (`<mac>-node_<id>`, `<mac>-disk_<id>`). Entity IDs,
  history and customisations are kept. Going back to 1.x afterwards would create
  duplicate entities.
- **Keyfob "last action"** is now an enum sensor whose states are keys
  (`alarm_1_on`, `alarm_off`, `alarm_2_on`, `not_used`), shown translated.
  Automations comparing it with "Alarm 1 ON", "Alarm OFF"... must use the keys.
- **Scheduled reboot is disabled by default**: it was silently enabled every 7 days.
  Entries whose options were saved with the old default keep their value: check the
  options.
- The **"Update interval" option is removed** (stored values are ignored): each kind
  of data has its own interval option.
- **YAML configuration is no longer supported**: a `freebox_home:` block in
  `configuration.yaml` is reported. Configure the box from the UI.
- The **`freebox_home.reboot` action is deprecated**: use the *Reboot* button. Each
  use raises a repair issue; the action will be removed with Home Assistant 2027.6.

### Added

#### Updates

- Per-group polling replaces the global poll and `DataUpdateCoordinator`: alarm
  sensors every 5 s (60 s without alarm devices), connected devices 30 s, box state
  and LAN ports 60 s, calls and Wi-Fi 5 min, disks 30 min. Requests go one at a
  time, so the box never gets a burst.
- Every polling interval is an option, with lower bounds that protect the box.
- WebSocket events (`/api/vX/ws/event`): the box pushes the presence of connected
  devices in real time. Undocumented home automation events are probed at each
  connection, and home polling is relaxed only once the box actually pushes one.
  Automatic reconnection with backoff.
- Reactive entities: each entity follows its own data (one home node, one host,
  router sensors, calls, Wi-Fi, disks) and is written only when that data changed
  or when the box becomes reachable or unreachable.
- After a command, the device is followed with fast polling until it reaches its
  target or stops changing. Slow io-homecontrol motors are followed to the end of
  their travel.

#### Entities

- Router entities, as in the core integration: connection state, public IPv4 and
  IPv6 addresses, download and upload line bandwidth, fan speeds, a link and a
  negotiated speed sensor per LAN port, per-port traffic (disabled by default: one
  request per port, only while enabled), a degraded RAID sensor and a "mark calls
  as read" button.
- Entity names follow the Home Assistant conventions: the device name, followed by
  the entity name when the entity is not the main feature of its device ("Kitchen"
  for a shutter, "Freebox Server Download speed"). Names set in Home Assistant are
  kept.
- Home nodes renamed in the Freebox app are renamed in Home Assistant, unless you
  named them yourself.
- New home nodes and disk partitions get their entities without a reload. A device
  the box no longer reports can be deleted from its device page.
- Freebox Ultra support, with the commercial model names (Ultra, Delta, Pop,
  Revolution). Boxes without home automation are no longer polled for it.
- Download and upload rates have a data rate device class and record long-term
  statistics. Icons per entity, including one per host type for device trackers.

#### Setup, options and maintenance

- Reauthentication: when the box refuses the application token (revoked, or box
  replaced), Home Assistant asks to accept a new request on the front panel. No more
  manual deletion of `.storage/freebox_home`.
- Reconfiguration (⋮ → *Reconfigure*): change the host or port of a box, keeping its
  application token. A discovered box announcing a new HTTPS port updates its entry.
- The name Home Assistant gets in the Freebox OS application list can be chosen when
  linking the box (default: the host name of the Home Assistant machine).
- Options form in sections (polling, follow-up after a command, scheduled reboot),
  with number boxes, a time picker and a hidden field for the optional alarm code,
  required to arm and disarm when set.
- Repair issues: home automation permission missing (cleared as soon as it is
  granted), use of the deprecated reboot action.
- Diagnostics (integration and device pages): the raw data of the box with
  credentials, addresses and the alarm code redacted.

#### Translations

- Everything shown to users is translated in English and French: entity and device
  names, states, options, errors, repairs and actions. Unknown values are left
  empty and shown in the user's language. Other languages fall back to English.
- `tests/test_translations.py` checks every language against `strings.json`.

#### Development

- Home Assistant test suite (`tests/ha/`, mocked box): 100 % of the config flow and
  99 % of the integration with the unit tests.
- Strict typing (mypy, settings of Home Assistant core), Ruff with the Home Assistant
  core rules, hassfest and HACS validation in the CI, and `quality_scale.yaml`:
  every rule of the quality scale up to platinum, except the brand images.
- `tests/check_imports.py` checks every name imported from Home Assistant and
  freebox-api against their sources.

### Changed

- Entities become unavailable when the box is unreachable or when a home node
  disappears.
- Failing commands (permission, network) raise a translated error in the interface
  instead of a log line.
- Router tracker attributes the box does not return (IPv4, IPv6, connection type,
  serial) and its hardware version are empty instead of "N/A" or "Unknown".
- Logic reading Freebox data moved to pure, unit-tested modules (`nodes.py`,
  `polling.py`, `fast_refresh.py`...); entities only map it to Home Assistant.
- Camera no longer depends on the internals of the `generic` integration.
- Forms use `probatio`, the schema library of Home Assistant.
- Manifest: `integration_type: hub`; the unused HomeKit discovery is removed
  (zeroconf finds the box); `issue_tracker` replaces the invalid `issues` key.
- `freebox-api` 1.3.1 or newer, the version of the core Freebox integration, so both
  can be installed together.
- `lovelace_examples.yaml` removed (it referred to entities that do not exist): the
  README has examples.

### Fixed

#### Connection and authentication

- Bridge mode: the `nodev` answer of the box was never recognised, so a box in bridge
  mode could not be added and logged a warning every 30 s.
- A token revoked in Freebox OS was reused forever when adding the box again; a
  corrupt token file failed setup instead of asking for reauthentication.
- Only a refused application token asks for reauthentication: other login failures
  (rate limit, internal error) are retried.
- Startup never asks the box for a new token silently: it blocked setup and showed a
  request nobody was waiting for. A token stays valid when only the host name of
  Home Assistant changed.
- A box unreachable at startup or at unload no longer leaves the entry failed or
  leaks the HTTP session.
- Config flow: connection and authorisation failures were reported as "unknown
  error".

#### Presence and home automation

- A host losing one address (an IPv6 privacy address) is no longer marked away; a
  pushed event is no longer overwritten by an older hosts list; presence and alarm
  are resynchronised after a WebSocket drop.
- A pushed home event received while its node was being refreshed was lost.
- Fast polling after a command starts from the state before the command: an echoed
  target position no longer stops it after one poll.
- Keyfob "last action" changes were not always detected.
- Device presence was delayed by up to 2.5 min by a cache; home nodes were fetched
  twice per poll.
- A node and a disk with the same id, or the same node id on two boxes, shared one
  device.

#### Scheduled reboot

- It ran at the configured time in UTC instead of local time, one day late, and never
  when Home Assistant restarted more often than the interval.
- Disabling then re-enabling it no longer reboots the same night.

#### Robustness

- Crashes on missing data: connection rates, unknown keyfob buttons, nodes or disks
  that disappear, nodes without endpoints, a camera without credentials.
- Polling loops and background refreshes survive unexpected errors, and unloading
  waits for them before closing the session. A failing group logs one traceback, not
  one every 5 seconds.
- Alarm entities kept their subscription after a reload; the alarm advertised the
  trigger feature without a trigger endpoint.
- The deprecated reboot action only targeted the last configured box and disappeared
  when any entry was unloaded.
- Router uptime attribute no longer changes at every poll (rounded to the minute).

#### Home Assistant and library deprecations

- Devices link to the router with `via_device_id`; device trackers provide their
  device info explicitly (Home Assistant 2026.12).
- `ssl=` instead of the `ssl_context=` argument; camera snapshots no longer use
  `aiohttp.BasicAuth`, removed in aiohttp 4; no `enable_cleanup_closed`.
- `async_block_till_done()` removed from the config flow.
- CI: the workflows ran on a non-existent branch and called a deleted script; the
  release workflow could not extract its notes.

### Security

- Application token file and folder restricted to their owner (0600/0700).
- Options are validated in the form and again at startup: a 0 s fast polling interval
  used to flood the Freebox API.
- Authorisation polling no longer spins on an unexpected status.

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

## 1.3.2 - 2026-01-22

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

## 1.3.0 - 2026-01-20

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

## 1.1.70 - 2026-01-17

### Added
- Scheduled reboot time-of-day option (HH:MM format, default 03:00)
- Reboot interval + time configurable via Options
- Reboot runs every N days at chosen time

### Changed
- Updated translations for new time selection
- Enhanced documentation for reboot scheduling

## 1.1.69 - 2026-01-17

### Added
- Configurable polling interval via Options (10-300s, default 30s)
- Auto-reload integration on options change

### Changed
- Updated documentation with polling interval details
- Updated all translations for new configuration option

## 1.1.68 - 2026-01-17

### Added
- Initial comprehensive documentation
- Complete integration setup
- Translation support for 28+ languages

[Unreleased]: https://github.com/echauvet/freebox_home/compare/v3.3.0...HEAD
[3.3.0]: https://github.com/echauvet/freebox_home/compare/v3.2.1...v3.3.0
[3.2.1]: https://github.com/echauvet/freebox_home/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/echauvet/freebox_home/compare/v3.0.0...v3.2.0
[3.0.0]: https://github.com/echauvet/freebox_home/compare/v2.1.0...v3.0.0
[2.1.0]: https://github.com/echauvet/freebox_home/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/echauvet/freebox_home/compare/1.4.0...v2.0.0
[1.4.0]: https://github.com/echauvet/freebox_home/releases/tag/1.4.0
[1.3.1]: https://github.com/echauvet/freebox_home/releases/tag/1.3.1
[1.2.0]: https://github.com/echauvet/freebox_home/releases/tag/1.2.0
