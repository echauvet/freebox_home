# Freebox Home for Home Assistant

[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)](https://github.com/echauvet/freebox_home/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.9+-green.svg)](https://www.home-assistant.io/)
[![HACS](https://img.shields.io/badge/HACS-Custom-blue.svg)](https://hacs.xyz/)
[![Validate](https://github.com/echauvet/freebox_home/actions/workflows/validate.yml/badge.svg)](https://github.com/echauvet/freebox_home/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-lightgrey.svg)](LICENSE)

Custom integration for Freebox servers running Freebox OS (**Ultra**, **Delta**,
**Pop**, **Revolution**): the router itself, the devices on its network and,
on boxes with home automation, the Freebox Home devices (alarm, sensors,
cameras, shutters).

## Supported devices

| Freebox server | Router, network, storage | Freebox Home |
|---|---|---|
| Ultra (v9) | yes | yes |
| Delta (v7) | yes | yes |
| Pop (v8) | yes | no home automation on this model |
| Revolution (v6) | yes | no home automation on this model |

Freebox Home devices: alarm (F-MSEC07A), motion sensors (F-HAPIR01A),
door/window sensors (F-HADWS01A), keyfobs (F-HAKFB01A), cameras (F-HACAM01A),
io-homecontrol shutters and windows, Somfy RTS shutters, and the boolean outputs
of other paired devices.

## Use cases

- Arm the alarm when everyone has left, using the device trackers of your phones.
- Get notified of a door opening or a motion while the alarm is armed.
- Close the shutters at sunset, open them in the morning.
- Watch the internet connection (state, rates, line bandwidth) and the box
  temperatures, and be told when the connection drops.
- Count missed calls and clear them from a dashboard.
- Reboot the box on a schedule, or with a button.

## Features

| Platform | Entities |
|---|---|
| Alarm control panel | Freebox alarm (away, home, disarm, trigger), optional code |
| Binary sensor | Motion (PIR), door/window opening, tamper, LAN port link, degraded RAID |
| Button | Reboot the Freebox, mark calls as read |
| Camera | Freebox cameras (HLS stream, snapshots) |
| Cover | io-homecontrol shutters with position, RTS shutters (up/down/stop) |
| Device tracker | Devices connected to the Freebox network |
| Sensor | Temperatures, fans, connection (rates, state, IPv4/IPv6, line bandwidth), LAN port speed and traffic, missed calls, disk free space, battery levels, keyfob last action |
| Switch | Wi-Fi, home automation boolean outputs |

Home automation entities are only created on boxes that have it (e.g. Delta,
Ultra) and once the **home** permission is granted to the application. A home
device renamed in the Freebox app is renamed in Home Assistant too, unless you
named it yourself in Home Assistant.

Entities are named after their device, followed by the entity name when they
are not its main feature: a shutter is simply "Kitchen", the download rate is
"Freebox Server Download speed". Entity and device names, states, options,
errors and repairs are translated in English and French, and follow the
language of Home Assistant; other languages fall back to English for what is
not translated yet (see CONTRIBUTING.md to add one).

The traffic sensors of the LAN ports are disabled by default: each one costs
a request per port, made only while it is enabled.

## How updates work

Entities never poll on their own: each one is updated only when its own data
changes.

- **Pushed by the box** over its WebSocket: presence of the connected devices,
  in real time; home automation changes too, on boxes that push them (the
  integration checks at each connection).
- **Polled per data group**, one request at a time so the box never gets a burst:

  | Data | Default interval |
  |---|---|
  | Alarm, motion and door sensors, keyfobs | 5 s (60 s without alarm devices), 5 min while pushed |
  | Connected devices (full list, safety net) | 30 s, 10 min while pushed |
  | Temperatures, fans, connection, box reachability | 60 s |
  | LAN ports (link, speed, traffic of enabled sensors) | 60 s |
  | Missed calls, Wi-Fi | 5 min |
  | Disks | 30 min |

  Each interval can be changed in the options (see below).

- **After a command** (shutter, switch, alarm), the device is followed every
  2 s until it reaches its target or stops changing.

The integration diagnostics show the current intervals and which events the
box pushes.

## Actions

| Action | Description |
|---|---|
| `freebox_home.reboot` | **Deprecated**: reboots every configured Freebox. Use the *Reboot* button of the box instead. Each use shows a repair issue; the action will be removed in a version released for Home Assistant 2027.6. |

The entities support the standard actions of their platform (`cover.open_cover`,
`alarm_control_panel.alarm_arm_away`, `switch.turn_off`, `button.press`...).

## Requirements

- Home Assistant 2026.9 or newer
- A Freebox server running Freebox OS
- `freebox-api` 1.3.1 (installed automatically)

## Installation

### HACS

1. HACS → three dots → **Custom repositories**: add
   `https://github.com/echauvet/freebox_home`, category **Integration**.
2. Install **Freebox Home**, then restart Home Assistant.

### Manual

Copy this repository into `config/custom_components/freebox_home/`, then restart
Home Assistant:

```bash
git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home
```

## Configuration

1. **Settings → Devices & services → Add integration → Freebox Home**, or accept
   the discovered Freebox.
2. Enter the host and port of the Freebox API: `mafreebox.freebox.fr` and `443`
   on the local network, or the remote access domain and HTTPS port shown in
   Freebox OS (for instance `xxxxxxxx.fbxos.fr` and a port such as `44392` on a
   Freebox Ultra).
3. Choose the name Home Assistant will have in Freebox OS (default: the host
   name of the Home Assistant machine), click **Submit**, then accept the
   request on the Freebox front panel (or in the Freebox Connect app).
4. In Freebox OS, **Settings → Access management → Applications**, grant
   Home Assistant the permissions it needs:
   - *Home automation and alarm* (home), *Cameras* (camera) for Freebox Home;
   - *Freebox settings* (settings) for the Wi-Fi switch and the reboot button;
   - *Calls* (calls) for the missed calls sensor and the "mark calls as read" button.

### Installation parameters

| Parameter | Description |
|---|---|
| Host | Address of the Freebox API: `mafreebox.freebox.fr` on the local network, or the remote access domain (`xxxxxxxx.fbxos.fr`). |
| Port | HTTPS port of the API: `443` locally, the port shown in Freebox OS for remote access. |
| Registration name | Name of the application in Freebox OS (*Access management*). Descriptive only: changing it does not invalidate the token. |

A box found on the network (zeroconf) fills in host and port. If its port
changes later (it may after a reboot), the entry follows it.

To change the host or port of a configured box: **Freebox Home → ⋮ →
Reconfigure**. The application token is kept: no new request on the box.

YAML configuration is not supported.

### Options

**Settings → Devices & services → Freebox Home → Configure**. The options are
grouped in sections; changing them reloads the integration.

| Section | Option | Range | Default |
|---|---|---|---|
| — | Alarm code (required to arm and disarm when set) | text | none |
| Polling | Home automation devices (while alarm sensors are present) | 2–300 s | 5 s |
| Polling | Connected devices | 10–600 s | 30 s |
| Polling | Box state (temperatures, fans, connection, reachability) | 15–600 s | 60 s |
| Polling | LAN ports | 15–600 s | 60 s |
| Polling | Calls | 60–3600 s | 300 s |
| Polling | Wi-Fi | 60–3600 s | 300 s |
| Polling | Disks | 300–86400 s | 1800 s |
| Follow-up after a command | Interval | 1–5 s | 2 s |
| Follow-up after a command | Maximum duration | 30–120 s | 60 s |
| Scheduled reboot | Reboot every N days | 0–30 (0 disables) | 0 |
| Scheduled reboot | Reboot time (local) | time | 03:00 |

Shorter polling intervals react faster but send more requests to the box; the
lower bounds keep it responsive. Home automation devices without alarm
sensors are polled every 60 s at least, and the slower rates used while the
box pushes changes (5 min for home automation, 10 min for connected devices)
still apply when they are longer than the option.

The scheduled reboot is opt-in: rebooting cuts internet, phone and the alarm
link. The date of the last reboot survives Home Assistant restarts.

## Examples

Notify when a door opens while the alarm is armed:

```yaml
automation:
  - alias: "Door opened while armed"
    triggers:
      - trigger: state
        entity_id: binary_sensor.front_door
        to: "on"
    conditions:
      - condition: state
        entity_id: alarm_control_panel.alarm
        state: [armed_away, armed_home]
    actions:
      - action: notify.notify
        data:
          message: "Front door opened while the alarm is armed"
```

Close the shutters at sunset:

```yaml
automation:
  - alias: "Close shutters at sunset"
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: cover.close_cover
        target:
          entity_id: [cover.kitchen, cover.living_room]
```

Be told when the internet connection drops:

```yaml
automation:
  - alias: "Internet down"
    triggers:
      - trigger: state
        entity_id: sensor.freebox_server_connection_state
        to: down
        for: "00:02:00"
    actions:
      - action: notify.notify
        data:
          message: "The Freebox lost its internet connection"
```

A dashboard card with the alarm and the missed calls:

```yaml
type: vertical-stack
cards:
  - type: alarm-panel
    entity: alarm_control_panel.alarm
    states: [arm_home, arm_away]
  - type: entities
    entities:
      - sensor.freebox_server_missed_calls
      - button.freebox_server_mark_calls_as_read
      - switch.freebox_server_wi_fi
```

Entity IDs depend on the names of your devices: check them in **Settings →
Devices & services → Entities**.

## Repairs

**Deprecated reboot action**: an automation or script uses `freebox_home.reboot`.
Replace it with `button.press` on the *Reboot* button of the box.

**Home automation permission missing**: the box has home automation but the
application cannot read it. In Freebox OS, **Settings → Access management →
Applications**, grant *Home automation and alarm*: the devices appear within
a minute, no reload needed.

## Known limitations

- The alarm "night" mode does not exist on the Freebox alarm.
- Sensor triggers (motion, opening) are polled every 5 s unless the box pushes
  them: a motion shorter than that may be missed.
- Temperatures, fans and LAN ports depend on the model: entities only exist for
  what the box reports.
- In bridge mode, the box does not know the connected devices: only the router
  tracker remains.
- Cameras are reached at their address on the Freebox network: stream and
  snapshots need Home Assistant on that network, even when it reaches the box
  through its remote access domain.
- Turning Wi-Fi off from Home Assistant also disconnects Home Assistant if it
  reaches the box over Wi-Fi.

## Troubleshooting

**"Reauthentication required"**: the Freebox refused the application token
(revoked in Freebox OS, or the box was replaced). Open the notification, click
**Submit** and accept the new request on the front panel.

**Home automation devices missing**: check the *home* permission in Freebox OS
(a repair issue says so when it is missing); the devices appear within a
minute once it is granted.

**A device does not update**: download the diagnostics (device page → ⋮ →
*Download diagnostics*): they contain the raw data the box returns, with
credentials and addresses redacted.

**Debug logs**: Freebox Home → ⋮ → *Enable debug logging*, reproduce the
problem, then disable it to download the log. Or in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.freebox_home: debug
```

**"Unable to connect"** at setup or after a restart: the box did not answer.
Check host and port (remote access must be enabled in Freebox OS to use the
`fbxos.fr` domain); Home Assistant retries on its own.

**A device was removed from the Freebox**: its entities become unavailable.
Delete it from its device page (⋮ → *Delete*), which is only offered once the
box no longer reports it.

When reporting an issue, include the Freebox model and firmware, the Home
Assistant version, the integration version and the relevant log lines.

## Removal

1. **Settings → Devices & services → Freebox Home → ⋮ → Delete**. The
   application token saved by Home Assistant and the reboot schedule are deleted
   too.
2. In Freebox OS, **Settings → Access management → Applications**, revoke the
   Home Assistant application.
3. With HACS, remove the repository from HACS; otherwise delete
   `config/custom_components/freebox_home/`. Restart Home Assistant.

## Development

Two test suites: `tests/` for the modules that interpret Freebox data (no
Home Assistant needed), `tests/ha/` for the integration in Home Assistant with
a mocked Freebox (100 % of the config flow, 99 % overall). The integration
follows the Home Assistant [quality scale](quality_scale.yaml) up to platinum,
brand images excepted.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the architecture and the checks to
run (Ruff, mypy, hassfest, tests and coverage).

## Credits

Based on the Home Assistant core Freebox integration, extended with Freebox
Home support. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame), [@echauvet](https://github.com/echauvet).

## License

Apache License 2.0, see [LICENSE](LICENSE). Version history in
[CHANGELOG.md](CHANGELOG.md).
