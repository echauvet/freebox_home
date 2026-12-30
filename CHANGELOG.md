# Changelog

All notable changes are documented here, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.5.0] - 2026-12-30

### Added

- Shutters and openers with a position (Somfy io, Velux...) are now `opening`
  or `closing` while they move.
- A cover moved by a remote or the Freebox app is followed as soon as a poll
  finds it between its end stops: its position is then refreshed every few
  seconds until it stops, as after a command from Home Assistant.
- The `homeassistant.update_entity` action reads a home device at once.
- Repair alert when the box reports a false position for an io-homecontrol
  cover: rebooting the box is advised, never done for this. It goes away once
  such a cover really moves.

### Changed

- Gentler on the box, about four times fewer requests while the alarm is
  disarmed: home devices are then read every 60 seconds instead of 10. The box
  state and the LAN ports are read every 10 minutes instead of 2 by default.
  For the alarm, only its state is read, no longer its whole node as well.

### Fixed

- Some boxes answer a command with a position the motor never had. It counted
  as a reaction and cleared the failures that reveal a hung io-homecontrol;
  now it counts neither as a reaction nor as a failure. Only a move at a
  believable speed is a reaction.

- Home sensors, alarm and covers no longer keep their last state when the box
  answers but its home automation does not: they are unavailable after three
  failed readings in a row, logged once.
- The automatic reboot no longer acts on a single blocked shutter (a Velux
  closed by the rain): two shutters in a row, or the same one three times, must
  ignore an order. A box that stops answering meanwhile no longer counts.
- An optional feature (fibre, downloads, Wi-Fi networks...) refused once by the
  box comes back by itself instead of staying unavailable until a reload.
- Reconfigure checks the new host and port with the box before saving them: with
  a saved authorization, a wrong address was accepted and broke the entry. The
  entry is then reloaded once instead of twice.
- The home automation permission granted after the setup is seen within a
  minute, as the repair alert says: the answer read when the session was opened
  was used again and again.
- Home entities are unavailable when the box reports no node at all, instead of
  keeping their last state.
- A device forgotten by the box is no longer shown as home, and can be deleted.
- A Freebox Player missing from one list comes back by itself.
- On boxes that push home events, a cover moved by a remote or the Freebox app
  is followed as well.
- The phones stop ringing when the integration is reloaded or Home Assistant
  stops while they ring.
- A cover command cancelled before it is sent (a script that restarts) no longer
  leaves the cover `opening` or `closing`, nor does the late failure of an older
  command end the travel of a newer one.
- The repair alert no longer says that the box was rebooted when it refused to.
- Checked against the documentation served by the box (API 16.1): adding a
  download, play and pause on a Freebox Player, turning one Wi-Fi network on or
  off, and 4G aggregation were sent in a form the box does not document.
- Parental control uses the user profiles of Freebox OS: the filters it relied on
  no longer work since API 8. One switch per profile replaces those per filter.
- The event connection and the polls no longer log in at the same time: it could
  leave a session open on the box, or have a valid authorization refused.
- An incomplete login answer is a refused login, not an unexpected error.
- READMEs: shorter, with a table of the options; the options page names parental
  control instead of the former filters.
- JSON cut short by a box that restarts is handled as no answer: the setup is
  retried instead of failing for good.
- The alarm is no longer always `unknown` on boxes that leave its state out of
  the node: it is read directly. An unknown state is logged.
- An alarm that can no longer be read is unavailable after three failures,
  instead of keeping its last state.
- A device deleted then seen again by the box is created again without a reload.
- Reconfigure refuses the address of another Freebox, and keeps the
  authorization when the host is only spelled differently.
- The phones also stop ringing when the box answers too late to the request.
- Changing the host leaves no copy of the authorization under the old address,
  nor under one that does not work.

### Security

- Diagnostics no longer contain the camera stream address (it holds the login
  and password), the alarm code and the pairing data of the home devices.
- The debug log no longer contains the alarm code, nor the values of pushed home
  events, which may hold it.

## [3.4.1] - 2026-12-15

### Fixed

- 3.4.0 lacked the Freebox root certificates (`api/freebox_certificates.pem`,
  left out by the `*.pem` rule of `.gitignore`): with 3.4.0, new or
  upgraded, the HTTPS connection to the box failed. Use 3.4.1 instead.

## [3.4.0] - 2026-12-15

The Freebox API is now built into the integration: no more dependency.

### Changed

- The integration no longer depends on the `freebox-api` library: the
  Freebox OS API is handled directly by its own code, in the new `api/`
  folder (login, application token, requests, event WebSocket, Freebox
  certificates). `manifest.json` has no requirement any more.
- Nothing to redo: the application token file keeps its format and place, so
  the saved authorization stays valid.
- Every call sent to the box is typed and tested against a fake box (verb,
  path and body of each request), without a Freebox: the tests hold for any
  model. The private workarounds around the library are gone (its own
  `open()`, error pages turned into errors, error codes read from messages,
  direct session access for the WebSocket and the download speed).
- Requests now send their JSON body with the `application/json` content
  type.
- Debug logs: the `freebox_api` logger is gone. Requests are logged by
  `custom_components.freebox_home.api` (already covered by "Enable debug
  logging" on the integration page, or by a `logger` entry for
  `custom_components.freebox_home`).

### For maintainers

- New folder `api/` (no Home Assistant code): `FreeboxClient` replaces
  `Freepybox`; errors keep their names (`AuthorizationError`,
  `HttpRequestError`, `InsufficientPermissionsError`, `InvalidTokenError`,
  `AppTokenMissingError`) and carry the box `error_code`.
- `box/open_helper.py` becomes `box/session.py` (HTTP session, pacing);
  `box/api.py` becomes `box/connect.py` (token location, open and close).
- `api_error_code` reads `error.error_code` instead of parsing the message.
- Settings services share `get_configuration` / `set_configuration`
  (`upnpigd`, `upnpav`, `airmedia`, `lcd`, `ftp`).
- The README is in French by default (`README.md`); the English version is
  `README.en.md`, with a language switch at the top of both.

## [3.3.4] - 2026-12-15

A release for maintainers: the code is reorganised, with no change for users.

### Changed

- Code organisation, no change in behaviour: the modules that talk to the box
  moved to `box/` (session, router, WebSocket, optional groups), and home
  automation (nodes, alarm, commands, fast refresh, io-homecontrol health)
  left the router for its own module, `box/home.py`. The router drops from
  1,085 to about 780 lines, and its two most complex functions (home node
  update, system update) are split into short steps.
- For code that imports the integration (forks, tests, scripts):
  - modules moved: `custom_components.freebox_home.router` becomes
    `custom_components.freebox_home.box.router`; likewise for `api`,
    `events`, `features` and `open_helper`;
  - home automation is reached through `router.home`: `router.home_nodes`
    becomes `router.home.nodes`, `router.home_granted` becomes
    `router.home.granted`, and `present_node_ids`, `io_health`,
    `start_fast_refresh`, `stop_fast_refresh`, `async_refresh_node` and
    `async_set_endpoint` moved the same way;
  - `_wake_group` and `_check_reachable` are now public, as `wake_group` and
    `check_reachable`.
- Easier to find your way in: the Architecture section of `CONTRIBUTING.md`
  has a "Where to look" table (task → file), `box/` and `logic/` each have a
  README listing their files, and the router tests are split by module
  (`test_api.py`, `test_home.py`, `test_router.py`).
- Easier to read: the router's methods are grouped in sections (setup,
  background updates, availability, pushed events, polled data, snapshots,
  actions, device), abbreviated names are spelled out, and the two longest
  setup functions (`async_setup_entry` of the integration and of the sensors)
  are split into named steps.

## [3.3.3] - 2026-12-15

### Fixed

- While the box restarts it answers with error pages instead of JSON:
  freebox-api then returned the raw HTTP response, which ended in
  `TypeError: 'ClientResponse' object is not iterable` in the home poll.
  Such an answer is now released and handled as "no answer".
- While the box restarts, the event WebSocket could count as connected although
  the box answered nothing and closed it at once. A connection now counts only
  once the box answers the LAN host events registration; otherwise it waits
  for the backoff.
- A poll waiting for its turn while the box was found down still ran, adding
  a timeout. It is now skipped.

### Changed

- Gentler on the box:
  - the HTTPS connection is kept open 50 s between requests (was 15 s; the
    box keeps it 60 s), sparing the box a TLS handshake for most requests;
  - at least 0.25 s between two requests, so the bursts of startup and of the
    return of the box after a reboot are spread out;
  - while the *home* permission is missing, it is checked once a minute
    instead of at every home poll (every 10 s by default).
- The alarm detail is read every 60 s instead of 30 s: 544 requests per hour
  instead of 604 with an alarm, default options and presence pushed (−67 %
  versus 2.0.0). An alarm armed or disarmed outside Home Assistant may take
  up to 60 s to show; keyfob presses and sensor changes still trigger an
  immediate read.
- A box that stops answering is noticed at the first request without answer
  (was: at the next box state poll, up to 2 min later): its entities become
  unavailable and only a reachability check runs, every 30 s, instead of
  every group hitting the restarting box.
- Events the box refuses on its event WebSocket (on a Delta: the 3 home
  events) are remembered across Home Assistant restarts, with the firmware
  version: each restart no longer costs one reconnection per refused event,
  nor the occasional 10 s wait for an answer. They are asked again after a
  firmware update. Removing the integration deletes this record.

## [3.3.2] - 2026-12-15

### Added

- Tests cover 100 % of the code (was 99.5 %), and the coverage check now
  fails below 100 %. They include a home event arriving while its node is
  being refreshed, LAN ports refused after startup, and errors while
  cleaning up a failed setup.
- Brand images (`brand/icon.png`, `brand/logo.png`): Home Assistant shows the
  Freebox Home icon and logo; the quality scale is complete up to platinum.

## [3.3.1] - 2026-12-15

### Fixed

- The Freebox Mini 4K (`fbxgw-r…/mini`) and Freebox One (`fbxgw-r…/one`) are
  no longer named "Freebox Revolution".
- The box firmware version (device page, router tracker attributes) follows a
  Freebox firmware update without restarting Home Assistant.
- Temperature sensors keep long-term statistics (state class `measurement`).
- A box that does not report `has_home_automation` (old firmware) now goes
  through the permissions step of the setup, as it is treated at startup.

### Changed

- README: per-model feature matrix covering the Mini 4K and the One (absent
  features marked with a red cross), links to each box's specifics, and
  cut-out photos of the Pop, Revolution and Mini 4K (Wikimedia Commons) in the
  supported-boxes image; Server Wi-Fi version per model; the Freebox One
  dates from 2018.
- Code: API session helpers (token file, login check, logout, error types)
  moved from `router.py` to `api.py`; duplicated entity-creation code in the
  sensor and binary sensor platforms merged; shorter comments, README and
  changelog.
- README: the permissions table lists those of the optional entities
  (parental control, download manager, Freebox Player control).

### Removed

- `validate_port`, an unused helper (the forms check the port themselves).

## [3.3.0] - 2026-12-13

### Added

- Optional API groups, disabled by default and polled only while one of their
  entities is enabled (new polling options, slow defaults):
  - settings: switches per Wi-Fi network, Wi-Fi schedule, DMZ, UPnP port
    mapping, Windows/Mac sharing, FTP, UPnP AV, AirMedia, 4G aggregation, LED
    strip; screen and LED strip brightness;
  - parental filters (Internet access switch) and port forwards;
  - line details: xDSL status, attenuation, noise margin, max rate, or fibre
    optical power and link;
  - downloads: rates, active tasks, download mode select, `freebox_home.add_download` action;
  - Freebox Players as media players (volume, media controls, open a URL);
  - buttons: WPS per Wi-Fi network, Wake-on-LAN per device, ring the DECT
    handsets or the analog phone;
  - devices connected per Wi-Fi network.
- A request the API refuses marks its feature unsupported until the next reload.

### Changed

- Code cleanup: shorter comments, generic helper for entities added after startup.

### Fixed

- Router `uptime` attribute is unknown, not "now", when the box omits it.
- Errors without a message (timeouts) are logged with their type.

## [3.2.1] - 2026-12-13

### Changed

- README updates (English and French): new introduction, architecture and entity-map diagrams.

## [3.2.0] - 2026-12-13

### Added

- French README ([README.fr.md](README.fr.md)).

### Fixed

- Disks, RAID arrays and LAN ports that disappear are removed; new RAID arrays
  and LAN ports are added without a reload.
- A setup failing after connection closes the API session and unloads the
  platforms already set up.

## [3.0.0] - 2026-12-13

### Removed

- **Conversion of 1.x entries.** A 1.x entry (config entry minor version below
  4) is refused with a *Migration error* and a repair issue. To keep entity IDs
  and history, install 2.1.0 and restart once first; otherwise delete and re-add
  the Freebox. Entries already running 2.x are not affected.

### Changed

- Pure logic moved to a `logic/` package, apart from the Home Assistant adapters.
- README rewritten, shorter and illustrated.

## [2.1.0] - 2026-12-13

### Added

- **Reboot when io-homecontrol hangs** (option, on by default): when two
  io-homecontrol shutters in a row ignore a move, with none working in between
  within an hour, the box is rebooted and a repair issue raised (option off:
  the issue only advises a reboot). Never within 6 h of a boot; the issue clears
  when a device reacts again. A daily reboot automation is no longer needed.
- Diagnostics show the box uptime and io-homecontrol health.
- Icons for line bandwidth, LAN port speed, traffic, link and tamper sensors.
- README section on box endurance.

### Changed

- New defaults (for entries that kept them): home automation 10 s (was 5 s),
  box state and LAN ports 2 min (was 60 s), follow-up after a command 3 s (was
  2 s). Set home automation back to 5 s for quicker motion and door sensors.
- Alarm state read every 30 s and when one of its sensors changes, instead of at
  every home poll: an alarm armed outside Home Assistant may take 30 s to show.
- About 600 requests an hour with an alarm and the defaults (about 1,650 in 2.0.0).
- Options section **Scheduled reboot** renamed **Reboot**.

### Fixed

- The event WebSocket reconnected at every refused home automation event,
  losing about 35 s of events at each start.
- A home event for a node whose refresh finished at once disabled later
  refreshes of that node.

## [2.0.0] - 2026-12-12

Full rework: pushed events and per-group polling (faster entities, fewer
requests), Home Assistant conventions and translations, core router entities,
rebuilt setup, recovery and options.

### Removed

- **Breaking:** "Update interval" option: each data group has its own interval.
- **Breaking:** YAML configuration: configure from the UI.

### Deprecated

- `freebox_home.reboot` action: use the *Reboot* button (repair issue on use;
  removal with Home Assistant 2027.6).

### Added

- Per-group polling (alarm 5 s, devices 30 s, box state and LAN ports 60 s,
  calls and Wi-Fi 5 min, disks 30 min), one request at a time, each interval an
  option with protective lower bounds.
- WebSocket events: real-time device presence, home automation events when the
  box pushes them, automatic reconnection.
- Entities update only when their own data changes; fast follow-up polling after
  a command until the device reaches its target.
- Router entities as in the core integration: connection state, public IPv4/IPv6,
  line bandwidth, fan speeds, LAN port link and speed, per-port traffic (disabled
  by default), degraded RAID sensor, "mark calls as read" button.
- Freebox Ultra support and commercial model names; boxes without home
  automation are not polled for it.
- New home nodes and disk partitions added without reload; renames in the
  Freebox app followed; stale devices deletable.
- Data rate device class and long-term statistics for rates; per-entity icons.
- Reauthentication, reconfiguration (host/port), choice of the application name.
- Options form in sections, with optional alarm code.
- Repair issues (missing home automation permission, deprecated action) and
  redacted diagnostics.
- English and French translations for everything shown to users.
- Test suite, strict typing, Ruff, hassfest and HACS validation in CI; platinum
  quality scale except brand images.

### Changed

- **Breaking:** requires Home Assistant 2026.9 or newer.
- **Breaking:** entries are migrated once at first start (stable unique IDs,
  box-scoped `<mac>-node_<id>` / `<mac>-disk_<id>` device identifiers); entity
  IDs and history are kept. Going back to 1.x creates duplicates.
- **Breaking:** keyfob "last action" is an enum sensor with keys (`alarm_1_on`,
  `alarm_off`, `alarm_2_on`, `not_used`): update automations comparing display text.
- **Breaking:** scheduled reboot is disabled by default (was silently on every
  7 days); entries saved with the old default keep it.
- Entities become unavailable when the box is unreachable or a node disappears.
- Failing commands raise a translated error in the interface.
- Missing router tracker attributes are empty instead of "N/A" or "Unknown".
- Requires `freebox-api` 1.3.1 or newer (same as the core integration).
- Manifest: `integration_type: hub`, HomeKit discovery removed, `issue_tracker` key.
- `lovelace_examples.yaml` removed (examples in the README).
- Internal refactors: pure logic modules, camera independent of `generic`, `probatio` forms.

### Fixed

- Bridge mode boxes could not be added.
- Token handling: revoked or corrupt tokens now trigger reauthentication; only a
  refused token does; no silent new-token request at startup.
- Unreachable box at startup or unload no longer fails the entry or leaks the session.
- Config flow errors reported as "unknown error".
- Presence: lost IPv6 address no longer marks a host away; stale host lists no
  longer overwrite pushed events; resync after WebSocket drops; 2.5 min cache delay removed.
- Lost home events during refresh; fast polling stopped early after a command;
  missed keyfob changes; nodes fetched twice per poll; shared devices for
  colliding ids.
- Scheduled reboot ran in UTC, one day late, or never; re-enabling it rebooted the same night.
- Crashes on missing data; polling loops survive errors; one traceback per
  failing group; alarm subscription leaks; deprecated action tied to the last box.
- Router uptime attribute rounded to the minute.
- Home Assistant 2026.12 and aiohttp 4 deprecations; CI and release workflow fixes.

### Security

- Token file and folder restricted to their owner (0600/0700).
- Options validated in the form and at startup (a 0 s interval flooded the API).
- Authorisation polling no longer spins on an unexpected status.

## [1.4.0] - 2026-01-22

### Added
- VERSION file.

### Fixed
- Unused imports and duplicate lines in cover.py and switch.py; legacy documentation markers.

## 1.3.2 - 2026-01-22

### Changed
- Lenient config and options flows with default values for missing options.
- GitHub Actions workflows (validate, HACS, release).

## [1.3.1] - 2026-01-22

### Added
- LICENSE (Apache 2.0), contribution, conduct and security policies, issue and PR templates, CI workflows.

### Changed
- PEP 8 / PEP 257 compliance and documentation cleanup.

## 1.3.0 - 2026-01-20

### Changed
- Documentation for polling intervals.

## [1.2.0] - 2026-01-17

### Changed
- Documentation updates.

## 1.1.70 - 2026-01-17

### Added
- Scheduled reboot time of day (HH:MM, default 03:00), every N days.

## 1.1.69 - 2026-01-17

### Added
- Configurable polling interval (10-300 s, default 30 s); reload on options change.

## 1.1.68 - 2026-01-17

### Added
- Initial release with documentation and translations.

[Unreleased]: https://github.com/echauvet/freebox_home/compare/v3.5.0...HEAD
[3.5.0]: https://github.com/echauvet/freebox_home/compare/v3.4.1...v3.5.0
[3.4.1]: https://github.com/echauvet/freebox_home/compare/v3.4.0...v3.4.1
[3.4.0]: https://github.com/echauvet/freebox_home/compare/v3.3.4...v3.4.0
[3.3.4]: https://github.com/echauvet/freebox_home/compare/v3.3.3...v3.3.4
[3.3.3]: https://github.com/echauvet/freebox_home/compare/v3.3.2...v3.3.3
[3.3.2]: https://github.com/echauvet/freebox_home/compare/v3.3.1...v3.3.2
[3.3.1]: https://github.com/echauvet/freebox_home/compare/v3.3.0...v3.3.1
[3.3.0]: https://github.com/echauvet/freebox_home/compare/v3.2.1...v3.3.0
[3.2.1]: https://github.com/echauvet/freebox_home/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/echauvet/freebox_home/compare/v3.0.0...v3.2.0
[3.0.0]: https://github.com/echauvet/freebox_home/compare/v2.1.0...v3.0.0
[2.1.0]: https://github.com/echauvet/freebox_home/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/echauvet/freebox_home/compare/1.4.0...v2.0.0
[1.4.0]: https://github.com/echauvet/freebox_home/releases/tag/1.4.0
[1.3.1]: https://github.com/echauvet/freebox_home/releases/tag/1.3.1
[1.2.0]: https://github.com/echauvet/freebox_home/releases/tag/1.2.0
