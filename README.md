# Freebox Home for Home Assistant

[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)](https://github.com/echauvet/freebox_home/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.8+-green.svg)](https://www.home-assistant.io/)
[![HACS](https://img.shields.io/badge/HACS-Custom-blue.svg)](https://hacs.xyz/)
[![Validate](https://github.com/echauvet/freebox_home/actions/workflows/validate.yml/badge.svg)](https://github.com/echauvet/freebox_home/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-lightgrey.svg)](LICENSE)

Custom integration for Freebox servers running Freebox OS (**Ultra**, **Delta**,
**Pop**, **Revolution**): the router itself, the devices on its network and,
on boxes with home automation, the Freebox Home devices (alarm, sensors,
cameras, shutters).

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
"Freebox Server Download speed". Names are translated in English and French.

The traffic sensors of the LAN ports are disabled by default: each one costs
a request per port, made only while it is enabled.

## How updates work

Entities never poll on their own: each one is updated only when its own data
changes.

- **Pushed by the box** over its WebSocket: presence of the connected devices,
  in real time.
- **Polled per data group**, one request at a time so the box never gets a burst:

  | Data | Interval |
  |---|---|
  | Alarm, motion and door sensors, keyfobs | 5 s (60 s without alarm devices) |
  | Connected devices (full list, safety net) | 30 s, 10 min while pushed |
  | Temperatures, fans, connection, box reachability | 60 s |
  | LAN ports (link, speed, traffic of enabled sensors) | 60 s |
  | Missed calls, Wi-Fi | 5 min |
  | Disks | 30 min |

- **After a command** (shutter, switch, alarm), the device is followed every
  2 s until it reaches its target or stops changing.

The integration diagnostics show the current intervals and which events the
box pushes.

## Requirements

- Home Assistant 2026.8 or newer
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

### Options

**Settings → Devices & services → Freebox Home → Configure**:

| Option | Range | Default |
|---|---|---|
| Fast polling interval after a command | 1–5 s | 2 s |
| Fast polling duration after a command | 30–120 s | 60 s |
| Scheduled reboot every N days | 0–30 (0 disables) | 0 |
| Scheduled reboot time (local) | HH:MM | 03:00 |
| Alarm code (required to arm and disarm when set) | text | none |

The scheduled reboot is opt-in: rebooting cuts internet, phone and the alarm
link. The date of the last reboot survives Home Assistant restarts.

## Troubleshooting

**"Reauthentication required"**: the Freebox refused the application token
(revoked in Freebox OS, or the box was replaced). Open the notification, click
**Submit** and accept the new request on the front panel.

**Home automation devices missing**: check the *home* permission in Freebox OS,
then reload the integration.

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

When reporting an issue, include the Freebox model and firmware, the Home
Assistant version, the integration version and the relevant log lines.

## Development

The modules that interpret Freebox data (`nodes.py`, `polling.py`,
`fast_refresh.py`, `pubsub.py`, `validation.py`, `utilities.py`) have no Home
Assistant import and are unit tested without Home Assistant:

```bash
cd tests && python3 -m pytest
```

Linting uses the Ruff rules of Home Assistant core. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the architecture and the checks to run.

## Credits

Based on the Home Assistant core Freebox integration, extended with Freebox
Home support. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame), [@echauvet](https://github.com/echauvet).

## License

Apache License 2.0, see [LICENSE](LICENSE). Version history in
[CHANGELOG.md](CHANGELOG.md).
