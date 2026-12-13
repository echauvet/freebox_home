<h1 align="center">Freebox Home for Home Assistant</h1>

<p align="center">
  Your Freebox server, the devices on its network and the Freebox Home alarm,
  sensors, cameras and shutters, in Home Assistant.
</p>

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases"><img src="https://img.shields.io/github/v/release/echauvet/freebox_home?label=release" alt="Release"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?logo=home-assistant&logoColor=white" alt="Home Assistant 2026.9+"></a>
  <a href="https://hacs.xyz/"><img src="https://img.shields.io/badge/HACS-custom-orange" alt="HACS custom repository"></a>
  <a href="https://github.com/echauvet/freebox_home/actions/workflows/validate.yml"><img src="https://github.com/echauvet/freebox_home/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-lightgrey" alt="License: Apache 2.0"></a>
</p>

---

## Highlights

- **Real-time presence**: the box pushes the arrival and departure of devices on
  its network over its WebSocket.
- **Alarm and sensors**: arm and disarm the Freebox alarm (with an optional code),
  and follow motion and door sensors, keyfobs and batteries.
- **Shutters and cameras**: io-homecontrol shutters with position, Somfy RTS
  shutters, and camera streams and snapshots.
- **The router itself**: connection state and rates, line bandwidth, public
  addresses, temperatures, fans, LAN ports, disks, Wi-Fi, calls and reboot.
- **Gentle on the box**: each kind of data is polled at its own rate, one request
  at a time, and entities are only updated when their data changes: about 600
  requests an hour with an alarm ([Box endurance](#box-endurance)). Every
  interval can be changed in the options.
- **Self-healing**: reboots the box when its io-homecontrol radio stops moving
  the shutters, a known failure after a day or two of uptime (can be turned off).
- **Translated**: English and French, following the language of Home Assistant.

## Contents

- [Supported boxes and devices](#supported-boxes-and-devices)
- [Entities](#entities)
- [Installation](#installation)
- [Configuration](#configuration)
- [Options](#options)
- [How updates work](#how-updates-work)
- [Box endurance](#box-endurance)
- [Upgrading from 1.x](#upgrading-from-1x)
- [Examples](#examples)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Removal](#removal)
- [Contributing](#contributing)

## Supported boxes and devices

| Your box | Launched | Recognize it by | Model id | Router, network, storage | Freebox Home |
|---|:---:|---|---|:---:|:---:|
| **Freebox Ultra** | 2024 | Wi-Fi 7, sold with the Player Pop or an Apple TV 4K | `fbxgw9-r1/full` | ✅ | ✅ |
| **Freebox Delta** | 2018 | Player made with Devialet; the Server holds the alarm hub | `fbxgw7-r1/full` | ✅ | ✅ |
| **Freebox Pop** | 2020 | Android TV player (Player Pop) | `fbxgw8-r1/full` | ✅ | — |
| **Freebox Revolution** | 2010 | Black Server designed by Philippe Starck, clock on its front | starts with `fbxgw-r` | ✅ | — |

Not sure which one you have? Its name is shown in **Freebox OS** and in the
Freebox app. Once the box is added, the device page in Home Assistant
shows it too, as *Freebox Delta* for example, with the model id above.

Pop and Revolution have no home automation: only the router, network and storage
entities exist on them.

Freebox Home devices: alarm (F-MSEC07A), motion sensors (F-HAPIR01A), door and
window sensors (F-HADWS01A), keyfobs (F-HAKFB01A), cameras (F-HACAM01A),
io-homecontrol shutters and windows, Somfy RTS shutters, and the boolean outputs
of other paired devices.

## Entities

| Platform | Entities |
|---|---|
| Alarm control panel | Freebox alarm: away, home, disarm, trigger; optional code |
| Binary sensor | Motion, door and window opening, tamper, LAN port link, degraded RAID |
| Button | Reboot the Freebox, mark calls as read |
| Camera | Freebox cameras: HLS stream, snapshots |
| Cover | io-homecontrol shutters with position, RTS shutters (up, down, stop) |
| Device tracker | Devices connected to the Freebox network, and the router |
| Sensor | Temperatures, fans, connection (state, rates, IPv4 and IPv6 addresses, line bandwidth), LAN port speed and traffic, missed calls, disk free space, battery levels, keyfob last action |
| Switch | Wi-Fi, boolean outputs of home automation devices |

- Home automation entities only exist on boxes that have it (Delta, Ultra), once
  the **home** permission is granted to the application.
- Entities are named after their device, followed by the entity name when they are
  not its main feature: a shutter is simply "Kitchen", the download rate is
  "Freebox Server Download speed".
- A home device renamed in the Freebox app is renamed in Home Assistant too,
  unless you named it yourself in Home Assistant.
- The traffic sensors of the LAN ports are disabled by default: each one costs a
  request to the box, made only while it is enabled.
- New home devices and disk partitions appear without a reload.

## Installation

Requirements: Home Assistant 2026.9 or newer, and a Freebox server running
Freebox OS. The `freebox-api` library (1.3.1 or newer) is installed
automatically.

### With HACS (recommended)

1. In HACS, open the three dots menu → **Custom repositories**, and add
   `https://github.com/echauvet/freebox_home` with the category **Integration**.
2. Install **Freebox Home**, then restart Home Assistant.

### Manually

Copy this repository into `config/custom_components/freebox_home/`, then restart
Home Assistant:

```bash
git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home
```

## Configuration

1. Go to **Settings → Devices & services → Add integration → Freebox Home**, or
   accept the discovered Freebox.
2. Enter the host and port of the Freebox API:
   - on the local network: `mafreebox.freebox.fr` and `443`;
   - remotely: the remote access domain and HTTPS port of the box, shown at
     http://mafreebox.freebox.fr/api_version (`api_domain` and `https_port`),
     for instance `xxxxxxxx.fbxos.fr` and `44392`.
3. Choose the name Home Assistant will have in Freebox OS (default: the host name
   of the Home Assistant machine), click **Submit**, then accept the request on
   the front panel of the Freebox (or in the Freebox Connect app).
4. In Freebox OS, **Settings → Access management → Applications**, grant Home
   Assistant the permissions it needs:

   | Permission | Needed for |
   |---|---|
   | *Home automation and alarm* (home) | Freebox Home devices |
   | *Cameras* (camera) | Camera streams and snapshots |
   | *Freebox settings* (settings) | Wi-Fi switch, reboot button |
   | *Calls* (calls) | Missed calls sensor, "mark calls as read" button |

A box found on the network fills in host and port itself; if its port changes
later (it may after a reboot), the entry follows it. To change the host or port
of a configured box, use **Freebox Home → ⋮ → Reconfigure**: the application token
is kept, so the box shows no new request. The registration name is descriptive
only: changing it does not invalidate the token.

YAML configuration is not supported.

## Options

**Settings → Devices & services → Freebox Home → Configure**. The options are
grouped in sections; saving them reloads the integration.

| Section | Option | Range | Default |
|---|---|---|---|
| — | Alarm code, required to arm and disarm when set | text | none |
| Polling | Home automation devices (while alarm sensors are present) | 2–300 s | 10 s |
| Polling | Connected devices | 10–600 s | 30 s |
| Polling | Box state: temperatures, fans, connection, reachability | 15–600 s | 120 s |
| Polling | LAN ports | 15–600 s | 120 s |
| Polling | Calls | 60–3600 s | 300 s |
| Polling | Wi-Fi | 60–3600 s | 300 s |
| Polling | Disks | 300–86400 s | 1800 s |
| Follow-up after a command | Interval | 1–5 s | 3 s |
| Follow-up after a command | Maximum duration | 30–120 s | 60 s |
| Reboot | Reboot when io-homecontrol hangs | on / off | on |
| Reboot | Reboot every N days | 0–30, 0 disables | 0 |
| Reboot | Reboot time (local) | time | 03:00 |

> [!NOTE]
> Shorter polling intervals react faster but send more requests to the box; the
> lower bounds keep it responsive. Home automation devices without alarm sensors
> are polled every 60 s at least, and the slower rates used while the box pushes
> changes (5 min for home automation, 10 min for connected devices) still apply
> when they are longer than the option.

> [!WARNING]
> A reboot cuts internet, phone and the alarm link for a few minutes. The
> scheduled reboot is off by default; the reboot on io-homecontrol trouble is on,
> as it only acts when the shutters are already out of order (see
> [Box endurance](#box-endurance)). The date of the last scheduled reboot
> survives Home Assistant restarts.

## How updates work

Entities never poll on their own: each one is updated only when its own data
changes, or when the box becomes reachable or unreachable.

- **Pushed by the box** over its WebSocket: the presence of connected devices, in
  real time, and home automation changes on boxes that push them (the integration
  checks at each connection).
- **Polled per kind of data**, one request at a time, so the box never gets a
  burst:

  | Data | Default interval |
  |---|---|
  | Alarm, motion and door sensors, keyfobs | 10 s; 60 s without alarm devices; 5 min while pushed |
  | Alarm state (detail of the alarm node) | 30 s, and at once when one of its sensors changes |
  | Connected devices (full list, safety net) | 30 s; 10 min while pushed |
  | Temperatures, fans, connection, reachability of the box | 2 min |
  | LAN ports: link, speed, traffic of enabled sensors | 2 min |
  | Missed calls, Wi-Fi | 5 min |
  | Disks | 30 min |

- **After a command** (shutter, switch, alarm), the device is followed every 3 s
  until it reaches its target or stops changing.

The diagnostics of the integration show the current intervals and which events
the box pushes.

## Box endurance

The Freebox is a fragile API server: under a steady flow of requests, some boxes
degrade after a day or two. Most often the io-homecontrol radio (Somfy io
shutters, Velux...) stops moving anything while the box still answers, and only
a reboot brings it back. The integration does two things about it: it asks the
box as little as possible, and it reboots the box itself when the radio hangs.

### Asking as little as possible

- **One request at a time**, never a burst, and each kind of data at its own
  rate (see [How updates work](#how-updates-work)).
- **Pushed rather than polled** whenever the box offers it: device presence
  comes over the WebSocket, so the full list of devices is only read every
  10 minutes. The WebSocket is up within seconds of a start: an event the box
  refuses (it then closes the connection) costs an immediate reconnection, not
  a growing delay.
- **No useless request**: the alarm detail is read every 30 s instead of at
  every poll (and at once when a sensor of the alarm changes); LAN port traffic
  is only read for enabled sensors; features the box refuses (RAID, LAN ports,
  hosts in bridge mode, home events) are not asked again.
- **One session, one WebSocket**: the session is reused until it expires and
  closed on unload; an event the box refuses is not offered again.
- **Defaults chosen for endurance**: home automation every 10 s, box state and
  LAN ports every 2 min, and a device followed every 3 s after a command.

<p align="center">
  <img src="docs/images/requests-per-hour.svg" width="760"
       alt="Requests per hour: 1,654 in 2.0.0, 604 in 2.1.0 and later (64 % fewer); home automation list 720 to 360, alarm detail 720 to 120, box state 120 to 60, LAN ports 60 to 30, devices, calls, Wi-Fi and disks 34">
</p>

With an alarm and its sensors, the defaults send about **600 requests an hour**,
against about 1,650 for 2.0.0. The home automation list is most of it: lowering
**Polling → Home automation devices** to 5 s makes motion and door sensors
quicker but about doubles the load. To keep the box steady:

- keep the intervals at their defaults or longer: lowering one is the first thing
  to undo if the box becomes unstable;
- enable the LAN port traffic sensors only where you need them: each costs one
  more request at every LAN ports poll.

### Rebooting the box when io-homecontrol hangs

The integration watches every move asked of an io-homecontrol shutter: it is
followed for the follow-up duration, and should move. After two moves in a row
within an hour that get no reaction, with none that worked in between, the
radio is taken as hung: the box is rebooted and a repair issue tells you. With
**Reboot → Reboot when io-homecontrol hangs** turned off, the issue only
advises a reboot.

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.svg" width="760"
       alt="Flow: a shutter not at its target is told to move and followed every 3 s for up to 60 s. If it moved, failures and issue are cleared. If not, and it is the second failure in a row within an hour, the box is rebooted with a repair issue when the option is on and the box has been up for 6 hours or more; otherwise a repair issue advises a reboot.">
</p>

Safeguards:

- Only moves count: a shutter already at its target, a stop command or a device
  that is not io-homecontrol never does.
- Never within 6 hours of the last boot of the box, so a reboot that does not
  help cannot loop.
- The issue goes away as soon as a device reacts again.

This replaces a daily reboot: an automation pressing the **Reboot** button every
night, or **Reboot → Reboot every N days**, can be turned off, and the box then
only reboots when it needs to. Both remain available.

> [!TIP]
> A hang is only seen when a shutter is told to move. Shutters moved every day
> by an automation (opening in the morning, closing at sunset...) make it seen
> within the first two moves after it happens.

### Checking what happened

| Where | What to look for |
|---|---|
| **Settings → Repairs** | *Freebox rebooted: io-homecontrol was hung*, or *io-homecontrol devices no longer respond* when the option is off |
| Home Assistant log | `io-homecontrol device … did not react to a command` for each move without reaction, then `io-homecontrol of Freebox … looks hung: rebooting the box` |
| Diagnostics of the integration | `io_homecontrol_hung`, `box_uptime` (seconds since the box booted), `poll_intervals` and the `events` the box pushes |

## Upgrading from 1.x

This version no longer converts the entries of 1.x: a Freebox set up with 1.x
stays in *Migration error*, with a repair issue explaining what to do. Either:

- **keep entity IDs and history**: install version
  [2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0), restart
  Home Assistant once so it converts the entry, then upgrade to this version
  (see the 2.0.0 notes in the [changelog](CHANGELOG.md) before doing so);
- **or start afresh**: delete the Freebox in **Settings → Devices & services**
  and add it again.

The `freebox_home.reboot` action is deprecated: use `button.press` on the
*Reboot* button of the box. It will be removed with Home Assistant 2027.6.

## Examples

Entity IDs depend on the names of your devices: check them in **Settings →
Devices & services → Entities**.

<details>
<summary><b>Notify when a door opens while the alarm is armed</b></summary>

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

</details>

<details>
<summary><b>Close the shutters at sunset</b></summary>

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

</details>

<details>
<summary><b>Be told when the internet connection drops</b></summary>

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

</details>

<details>
<summary><b>Use the keyfob last action in a template</b></summary>

```yaml
template:
  - binary_sensor:
      - name: "Alarm armed from the keyfob"
        state: "{{ states('sensor.keyfob_last_action') in ['alarm_1_on', 'alarm_2_on'] }}"
```

</details>

<details>
<summary><b>Dashboard card with the alarm and the missed calls</b></summary>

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

</details>

## Troubleshooting

| Symptom | What to do |
|---|---|
| **"Reauthentication required"** | The Freebox refused the application token (revoked in Freebox OS, or the box was replaced). Open the notification, click **Submit** and accept the new request on the front panel. |
| **"Unable to connect"** at setup or after a restart | The box did not answer. Check host and port; remote access must be enabled in Freebox OS to use the `fbxos.fr` domain. Home Assistant retries on its own. |
| **"Migration error"** after an upgrade | The Freebox was set up with 1.x, whose entries are no longer converted: see [Upgrading from 1.x](#upgrading-from-1x). |
| **Home automation devices missing** | Grant the *home* permission in Freebox OS (a repair issue says so when it is missing): the devices appear within a minute, no reload needed. |
| **Repair: deprecated reboot action** | An automation or script uses `freebox_home.reboot`: replace it with `button.press` on the *Reboot* button of the box. |
| **A device does not update** | Download its diagnostics (device page → ⋮ → *Download diagnostics*): they contain the raw data of the box, with credentials and addresses redacted. |
| **io-homecontrol shutters no longer move** | The radio stack of the box is hung, usually after a day or two: reboot the box, or let the integration do it (see [Box endurance](#box-endurance)). |
| **A device was removed from the Freebox** | Its entities become unavailable. Delete it from its device page (⋮ → *Delete*), offered once the box no longer reports it. |

To get debug logs, open **Freebox Home → ⋮ → Enable debug logging**, reproduce
the problem, then disable it to download the log. Or in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.freebox_home: debug
```

When reporting an issue, include the Freebox model and firmware, the Home
Assistant version, the integration version and the relevant log lines.

## Known limitations

- The Freebox alarm has no "night" mode.
- An alarm armed or disarmed outside Home Assistant (keyfob, Freebox app) may
  take up to 30 s to show, unless one of its sensors changes meanwhile.
- A hung io-homecontrol stack is only noticed when a shutter is told to move: a
  hang with no command goes unseen until the next one.
- Motion and opening sensors are polled every 10 s unless the box pushes them: a
  motion shorter than that may be missed (the box itself still sees it, and
  triggers the alarm).
- Temperatures, fans and LAN ports depend on the model: entities only exist for
  what the box reports.
- In bridge mode the box does not know the connected devices: only the router
  tracker remains.
- Cameras are reached at their address on the Freebox network: their stream and
  snapshots need Home Assistant on that network, even when it reaches the box
  through its remote access domain.
- Turning Wi-Fi off from Home Assistant also disconnects Home Assistant if it
  reaches the box over Wi-Fi.

## Removal

1. **Settings → Devices & services → Freebox Home → ⋮ → Delete**. The application
   token saved by Home Assistant and the reboot schedule are deleted too.
2. In Freebox OS, **Settings → Access management → Applications**, revoke the
   Home Assistant application.
3. With HACS, remove the repository from HACS; otherwise delete
   `config/custom_components/freebox_home/`. Restart Home Assistant.

## Contributing

Contributions are welcome: bug reports, translations and code. The integration has
two test suites (the logic that reads Freebox data, and the integration in Home
Assistant with a mocked box) and follows the Home Assistant
[quality scale](quality_scale.yaml) up to platinum, brand images excepted. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the architecture, the checks to run and how
to add a language.

## Credits and license

Based on the Home Assistant core Freebox integration, extended with Freebox Home
support. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) and
[@echauvet](https://github.com/echauvet).

Released under the [Apache License 2.0](LICENSE).
