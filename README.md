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

<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases/tag/v3.3.0">
    <img src="https://img.shields.io/badge/version-3.3.0-2ea44f?style=for-the-badge"
         alt="Version 3.3.0">
  </a>
</p>

<p align="center">
  <img src="docs/images/highlights.svg" width="760"
       alt="Presence of devices pushed in real time; Freebox alarm with sensors and keyfobs; io-homecontrol and RTS shutters and camera streams; the router: connection, ports, disks, Wi-Fi and calls; self-healing: the box is rebooted when io-homecontrol hangs">
</p>

<table>
<tr>
<td><b>⚡ Real time</b><br>Devices arriving or leaving the network are pushed by the box.</td>
<td><b>🛡️ Gentle on the box</b><br>One request at a time, about 600 requests/hour with an alarm.</td>
</tr>
<tr>
<td><b>🔧 Self-healing</b><br>Reboots the box when io-homecontrol stops responding.</td>
<td><b>🌍 Bilingual</b><br>English and French, matching Home Assistant.</td>
</tr>
</table>

> [!TIP]
> **New in 3.3.0:** most of the Freebox API is now available: Wi-Fi networks,
> parental filters, port forwards, shares, screen, 4G, xDSL/fibre line, downloads,
> Freebox Players, Wake-on-LAN and phone ring. These entities are disabled by
> default and cost no request until you enable them.

<p align="center">
  <a href="#supported-boxes">Supported boxes</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#entities">Entities</a> ·
  <a href="#options">Options</a> ·
  <a href="#how-updates-work">How updates work</a> ·
  <a href="#box-endurance">Box endurance</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

## Architecture

<p align="center">
  <img src="docs/images/architecture.svg" width="760"
       alt="Architecture: Home Assistant, Freebox Home, one serialized API session, REST polling, WebSocket events, router state, change topics and entities">
</p>

The integration keeps one serialized API session, publishes only changed data,
and lets every entity update without polling the box itself.

## Supported boxes

<p align="center">
  <img src="docs/images/supported-boxes.svg" width="760"
       alt="Supported Freebox servers: Ultra (2024, fbxgw9) and Delta (2018, fbxgw7) with router, network, storage and Freebox Home; Pop (2020, fbxgw8) and Revolution (2010, fbxgw-r) with router, network and storage only">
</p>

| Your box | Launched | Recognize it by | Model id | Router, network, storage | Freebox Home |
|---|:---:|---|---|:---:|:---:|
| **Freebox Ultra** | 2024 | Wi-Fi 7, sold with the Player Pop or an Apple TV 4K | `fbxgw9-r1/full` | ✅ | ✅ |
| **Freebox Delta** | 2018 | Player made with Devialet; the Server holds the alarm hub | `fbxgw7-r1/full` | ✅ | ✅ |
| **Freebox Pop** | 2020 | Android TV player (Player Pop) | `fbxgw8-r1/full` | ✅ | — |
| **Freebox Revolution** | 2010 | Black Server designed by Philippe Starck, clock on its front | starts with `fbxgw-r` | ✅ | — |

Not sure which one you have? Its name is shown in **Freebox OS** and in the
Freebox app; once the box is added, its device page in Home Assistant shows it
too, with the model id above.

**Freebox Home devices** (Ultra and Delta): alarm (F-MSEC07A), motion sensors
(F-HAPIR01A), door and window sensors (F-HADWS01A), keyfobs (F-HAKFB01A),
cameras (F-HACAM01A), io-homecontrol shutters and windows, Somfy RTS shutters,
and the boolean outputs of other paired devices.

## Installation

Requires Home Assistant 2026.9 or newer; the `freebox-api` library (1.3.1 or
newer) is installed automatically.

**With HACS** (recommended): open the three dots menu → **Custom repositories**,
add `https://github.com/echauvet/freebox_home` as an **Integration**, install
**Freebox Home**, then restart Home Assistant.

<details>
<summary><b>Manually</b></summary>

Copy this repository into `config/custom_components/freebox_home/`, then restart
Home Assistant:

```bash
git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home
```

</details>

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.svg" width="760"
       alt="Three steps: 1. add Freebox Home in Settings, Devices and services; 2. accept the request on the front panel of the Freebox Server or in the Freebox Connect app; 3. grant the permissions in Freebox OS, Access management, Applications">
</p>

1. **Settings → Devices & services → Add integration → Freebox Home**, or accept
   the discovered Freebox. On the local network, the host is
   `mafreebox.freebox.fr` and the port `443`.
2. Click **Submit**, then accept the request on the front panel of the Freebox
   (or in the Freebox Connect app).
3. In Freebox OS, **Settings → Access management → Applications**, grant Home
   Assistant what it needs:

   | Permission | Needed for |
   |---|---|
   | *Home automation and alarm* (home) | Freebox Home devices |
   | *Cameras* (camera) | Camera streams and snapshots |
   | *Freebox settings* (settings) | Wi-Fi switch, reboot button |
   | *Calls* (calls) | Missed calls sensor, "mark calls as read" button |

<details>
<summary><b>Remote access, name in Freebox OS, changing the host</b></summary>

- **Remotely**, use the remote access domain and HTTPS port of the box, shown at
  http://mafreebox.freebox.fr/api_version (`api_domain` and `https_port`), for
  instance `xxxxxxxx.fbxos.fr` and `44392`.
- The **name** Home Assistant has in Freebox OS defaults to the host name of the
  Home Assistant machine. It is descriptive only: changing it does not
  invalidate the token.
- A box found on the network fills in host and port itself, and the entry
  follows its port if it changes (it may after a reboot).
- To change the host or port, use **Freebox Home → ⋮ → Reconfigure**: the
  application token is kept, so the box shows no new request.
- YAML configuration is not supported.

</details>

## Entities

| Platform | Entities |
|---|---|
| Alarm control panel | Freebox alarm: away, home, disarm, trigger; optional code |
| Binary sensor | Motion, door and window opening, tamper, LAN port link, degraded RAID, fibre link* |
| Button | Reboot the Freebox, mark calls as read, ring DECT / analog phones*, WPS per Wi-Fi network*, Wake-on-LAN per device* |
| Camera | Freebox cameras: HLS stream, snapshots |
| Cover | io-homecontrol shutters with position, RTS shutters (up, down, stop) |
| Device tracker | Devices connected to the Freebox network, and the router |
| Media player | Freebox Players*: state, volume, play/pause/stop, next/previous, open a URL |
| Number | Screen and LED strip brightness* |
| Select | Download mode* (normal, slow, paused, scheduled) |
| Sensor | Temperatures, fans, connection (state, rates, IPv4 and IPv6 addresses, line bandwidth), LAN port speed and traffic, missed calls, disk free space, battery levels, keyfob last action; xDSL line (status, attenuation, noise margin, max rate) or fibre optical power*, download rates and active downloads*, devices per Wi-Fi network* |
| Switch | Wi-Fi, boolean outputs of home automation devices; per Wi-Fi network*, Wi-Fi schedule*, parental filters (Internet access)*, port forwards*, DMZ*, UPnP*, Windows / Mac sharing*, FTP*, UPnP AV*, AirMedia*, 4G aggregation*, LED strip* |

\* Disabled by default: the box is only asked for this data while one of these
entities is enabled (see [Box endurance](#box-endurance)). The
`freebox_home.add_download` action adds a download from a URL or magnet link.

<p align="center">
  <img src="docs/images/entity-map.svg" width="760"
       alt="Entity map: router, Freebox Home, network and storage produce sensors, alarm, covers, cameras, trackers, LAN ports, disks and RAID entities">
</p>

<details>
<summary><b>Naming, renaming and disabled entities</b></summary>

- Home automation entities only exist on boxes that have it (Ultra, Delta), once
  the **home** permission is granted.
- Entities are named after their device, followed by the entity name when they
  are not its main feature: a shutter is simply "Kitchen", the download rate is
  "Freebox Server Download speed".
- A home device renamed in the Freebox app is renamed in Home Assistant too,
  unless you named it yourself in Home Assistant.
- The traffic sensors of the LAN ports are disabled by default: each one costs a
  request to the box, made only while it is enabled.
- New home devices and disk partitions appear without a reload.

</details>

## Options

**Settings → Devices & services → Freebox Home → Configure**; saving reloads the
integration.

| Section | Option | Range | Default |
|---|---|---|---|
| — | Alarm code, required to arm and disarm when set | text | none |
| Polling | Home automation devices (while alarm sensors are present) | 2–300 s | 10 s |
| Polling | Connected devices | 10–600 s | 30 s |
| Polling | Box state: temperatures, fans, connection, reachability | 15–600 s | 120 s |
| Polling | LAN ports | 15–600 s | 120 s |
| Polling | Calls · Wi-Fi | 60–3600 s | 300 s |
| Polling | Disks | 300–86400 s | 1800 s |
| Polling | Box settings* · Line details* | 60–86400 s · 60–3600 s | 900 s · 300 s |
| Polling | Downloads* · Freebox Players* | 15–3600 s · 10–600 s | 60 s · 30 s |
| Follow-up after a command | Interval · Maximum duration | 1–5 s · 30–120 s | 3 s · 60 s |
| Reboot | Reboot when io-homecontrol hangs | on / off | **on** |
| Reboot | Reboot every N days · at time (local) | 0–30 (0 disables) · time | 0 · 03:00 |

> [!NOTE]
> Shorter intervals react faster but load the box more. Home automation devices
> without alarm sensors are polled every 60 s at least, and the slower rates
> used while the box pushes changes (5 min for home automation, 10 min for
> connected devices) apply when they are longer than the option.

> [!WARNING]
> A reboot cuts internet, phone and the alarm link for a few minutes. The
> scheduled reboot is off by default; the reboot on io-homecontrol trouble is
> on, as it only acts when the shutters are already out of order.

## How updates work

<p align="center">
  <img src="docs/images/update-flow.svg" width="760"
       alt="The Freebox pushes device presence and home events over one WebSocket; the rest is polled one request at a time: alarm and sensors 10 s, alarm state 30 s, box state and LAN ports 2 min, calls and Wi-Fi 5 min, device list 10 min, disks 30 min; after a command, every 3 s for up to 60 s">
</p>

- Entities never poll on their own: each one is updated only when its data
  changes, or when the box becomes reachable or unreachable.
- **Pushed**: device presence in real time, and home automation changes on
  boxes that push them (checked at each connection).
- **Polled** one request at a time, at the rates above. Home automation slows to
  60 s without alarm devices and 5 min while pushed; the full device list is read
  every 30 s when presence is not pushed. The alarm state is also read at once
  when one of its sensors changes.
- **After a command** (shutter, switch, alarm), the device is followed every 3 s
  until it reaches its target or stops changing.

The diagnostics of the integration show the current intervals and the events the
box pushes.

## Box endurance

The Freebox is a fragile API server: under a steady flow of requests, some boxes
degrade after a day or two. Most often the **io-homecontrol radio** (Somfy io
shutters, Velux...) stops moving anything while the box still answers, and only
a reboot brings it back. The integration asks the box as little as possible,
and reboots it itself when the radio hangs.

<p align="center">
  <img src="docs/images/requests-per-hour.svg" width="760"
       alt="Requests per hour: 1,654 in 2.0.0, 604 in 3.3.0 as since 2.1.0 (64 % fewer); home automation list 720 to 360, alarm detail 720 to 120, box state 120 to 60, LAN ports 60 to 30, devices, calls, Wi-Fi and disks 34">
</p>

| | How |
|---|---|
| **No burst** | One request at a time, each kind of data at its own rate. |
| **Pushed, not polled** | Device presence comes over the WebSocket, so the full device list is read every 10 min only. The WebSocket is up within seconds of a start: an event the box refuses costs one immediate reconnection, not a growing delay. |
| **No useless request** | Alarm detail every 30 s instead of at every poll; LAN port traffic only for enabled sensors; features the box refuses (RAID, LAN ports, hosts in bridge mode, home events) are not asked again. |
| **One session, one WebSocket** | The session is reused until it expires and closed on unload. |

To keep the box steady, leave the intervals at their defaults or longer (lowering
one is the first thing to undo if it becomes unstable), and enable LAN port
traffic sensors only where needed. Home automation at 5 s instead of 10 s makes
sensors quicker but about doubles the load.

### Rebooting when io-homecontrol hangs

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.svg" width="760"
       alt="Flow: a shutter not at its target is told to move and followed every 3 s for up to 60 s. If it moved, failures and issue are cleared. If not, and it is the second failure in a row within an hour, the box is rebooted with a repair issue when the option is on and the box has been up for 6 hours or more; otherwise a repair issue advises a reboot.">
</p>

Two moves in a row within an hour that get no reaction mean the radio is hung:
the box is rebooted and a repair issue tells you. With **Reboot → Reboot when
io-homecontrol hangs** turned off, the issue only advises a reboot.

- Only moves count: a shutter already at its target, a stop command or a device
  that is not io-homecontrol never does.
- Never within 6 hours of the last boot, so a reboot that does not help cannot
  loop.
- The issue goes away as soon as a device reacts again.

> [!TIP]
> This replaces a daily reboot: an automation pressing **Reboot** every night,
> or **Reboot every N days**, can be turned off. A hang is only seen when a
> shutter is told to move, so shutters moved daily by an automation reveal it
> within two moves.

| Where | What to look for |
|---|---|
| **Settings → Repairs** | *Freebox rebooted: io-homecontrol was hung*, or *io-homecontrol devices no longer respond* when the option is off |
| Home Assistant log | `io-homecontrol device … did not react to a command`, then `io-homecontrol of Freebox … looks hung: rebooting the box` |
| Diagnostics | `io_homecontrol_hung`, `box_uptime` (seconds since the box booted), `poll_intervals`, `events` |

## Upgrading from 1.x

Entries created with 1.x are no longer converted: they stay in *Migration
error*, with a repair issue. Either **keep entity IDs and history** by installing
[2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) first and
restarting Home Assistant once (read the 2.0.0 notes of the
[changelog](CHANGELOG.md) before), or **start afresh** by deleting the Freebox in
**Settings → Devices & services** and adding it again.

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
| **"Reauthentication required"** | The box refused the application token (revoked, or box replaced). Open the notification, click **Submit** and accept the new request on the front panel. |
| **"Unable to connect"** | Check host and port; the `fbxos.fr` domain needs remote access enabled in Freebox OS. Home Assistant retries on its own. |
| **"Migration error"** after an upgrade | The entry was created with 1.x: see [Upgrading from 1.x](#upgrading-from-1x). |
| **Home automation devices missing** | Grant the *home* permission in Freebox OS (a repair issue says so): they appear within a minute, no reload needed. |
| **io-homecontrol shutters no longer move** | The radio of the box is hung: reboot it, or let the integration do it ([Box endurance](#rebooting-when-io-homecontrol-hangs)). |
| **Repair: deprecated reboot action** | Replace `freebox_home.reboot` with `button.press` on the *Reboot* button. |
| **A device does not update** | Download its diagnostics (device page → ⋮ → *Download diagnostics*): raw data of the box, credentials and addresses redacted. |
| **A device was removed from the Freebox** | Its entities become unavailable: delete it from its device page (⋮ → *Delete*). |

<details>
<summary><b>Debug logs and reporting an issue</b></summary>

Open **Freebox Home → ⋮ → Enable debug logging**, reproduce the problem, then
disable it to download the log. Or in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.freebox_home: debug
```

When reporting an issue, include the Freebox model and firmware, the Home
Assistant version, the integration version and the relevant log lines.

</details>

## Known limitations

- The Freebox alarm has no "night" mode.
- An alarm armed or disarmed outside Home Assistant (keyfob, Freebox app) may
  take up to 30 s to show, unless one of its sensors changes meanwhile.
- Motion and opening sensors are polled every 10 s unless the box pushes them: a
  shorter motion may be missed (the box still sees it and triggers the alarm).
- A hung io-homecontrol radio is only noticed when a shutter is told to move.
- Temperatures, fans and LAN ports depend on the model: entities only exist for
  what the box reports.
- In bridge mode the box does not know the connected devices: only the router
  tracker remains.
- Cameras are reached at their address on the Freebox network: streams and
  snapshots need Home Assistant on that network, even when it reaches the box
  remotely.
- Turning Wi-Fi off also disconnects Home Assistant if it reaches the box over
  Wi-Fi.

## Removal

1. **Settings → Devices & services → Freebox Home → ⋮ → Delete**: the application
   token and the reboot schedule are deleted too.
2. In Freebox OS, **Settings → Access management → Applications**, revoke Home
   Assistant.
3. Remove the repository from HACS, or delete
   `config/custom_components/freebox_home/`, then restart Home Assistant.

## Contributing

Bug reports, translations and code are welcome. The integration has two test
suites (the logic that reads Freebox data, and the integration in Home Assistant
with a mocked box) and follows the Home Assistant [quality
scale](quality_scale.yaml) up to platinum, brand images excepted. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the architecture, the checks and how to
add a language.

## Credits and license

Based on the Home Assistant core Freebox integration, extended with Freebox Home
support. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) and
[@echauvet](https://github.com/echauvet).

Released under the [Apache License 2.0](LICENSE).

<sub>Freebox is a trademark of Free SAS. This project is not affiliated with or
endorsed by Free; the illustrations are drawn for this README.</sub>
