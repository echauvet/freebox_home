<p align="center">
  <a href="README.md"><img src="docs/images/lang-fr-off.svg" height="48" alt="Lire en français"></a>
  &nbsp;
  <a href="README.en.md"><img src="docs/images/lang-en-on.svg" height="48" alt="English (this version)"></a>
</p>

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

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases/tag/v3.4.1">
    <img src="https://img.shields.io/badge/version-3.4.1-2ea44f?style=for-the-badge"
         alt="Version 3.4.1">
  </a>
</p>

<p align="center">
  <img src="docs/images/highlights.svg" width="760"
       alt="Presence of devices pushed in real time; Freebox alarm with sensors and keyfobs; io-homecontrol and RTS shutters and camera streams; the router: connection, ports, disks, Wi-Fi and calls; self-healing: the box is rebooted when io-homecontrol hangs">
</p>

> [!TIP]
> **New in 3.4:** the Freebox API is now built into the integration
> ([`api/`](api) folder). No more dependency on the official `freebox-api` library:
> nothing extra to install, and every request sent to the box is typed and
> tested. Your application token is kept: nothing to redo. Install 3.4.1:
> 3.4.0 was missing a file.
> [Why](#a-built-in-freebox-api-goodbye-to-the-official-library)
>
> **3.3.4**, for maintainers: the code is reorganised (modules that talk to
> the box in `box/`, home automation in its own module), with no change for
> users. See [Contributing](#contributing-credits-and-license).
>
> **3.3.3:** gentler on the box (67 % fewer requests than 2.0.0, kept-alive
> connection, spaced requests), and box reboots handled cleanly: entities go
> unavailable at once and come back as soon as the box answers.
>
> **3.3.2:** the Freebox Home icon and logo in Home Assistant, and the
> quality scale complete up to platinum, with every line of code tested.
>
> **3.3.1:** the Mini 4K and the One are recognized, a guide per box model,
> and firmware updates are followed without a restart.
>
> **Since 3.3.0:** most of the Freebox API is available: Wi-Fi networks,
> parental filters, port forwards, shares, screen, 4G, xDSL/fibre line, downloads,
> Freebox Players, Wake-on-LAN and phone ring. These entities are disabled by
> default and cost no request until you enable them.

<p align="center">
  <a href="#supported-boxes">Supported boxes</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#entities">Entities</a> ·
  <a href="#options">Options</a> ·
  <a href="#how-updates-work">How updates work</a> ·
  <a href="#box-endurance">Box endurance</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

## Supported boxes

<p align="center">
  <img src="docs/images/supported-boxes.svg" width="760"
       alt="Supported Freebox servers: Ultra (2024, fbxgw9) and Delta (2018, fbxgw7) with Freebox Home; Pop (2020, fbxgw8), Revolution (2010, fbxgw-r…/full), Mini 4K (2015, fbxgw-r…/mini) and One (2018, fbxgw-r…/one) without it. Every model: router, network, storage, Wi-Fi, parental control, port forwards, Wake-on-LAN, shares, downloads. Delta: 4G aggregation and Player control; Pop: Player control; Revolution: LCD screen brightness, no 4G aggregation">
  <br><sub>Photos from Wikimedia Commons, cut out: Pop by
  <a href="https://commons.wikimedia.org/wiki/File:Freebox_Pop_Server_V8.jpg">AmineDu60</a>,
  Revolution by <a href="https://commons.wikimedia.org/wiki/File:Freebox_v6_-1010617.jpg">Weweje</a> (CC BY-SA 3.0),
  Mini 4K by <a href="https://commons.wikimedia.org/wiki/File:Freebox_mini_4k.jpg">Weweje</a>;
  CC BY-SA 4.0 unless stated. No free photo of the Ultra, Delta or One yet.</sub>
</p>

**Your box:** [Ultra](#freebox-ultra) · [Delta](#freebox-delta) · [Pop](#freebox-pop) · [Revolution](#freebox-revolution) · [Mini 4K](#freebox-mini-4k) · [One](#freebox-one)

| Your box | Launched | Recognize it by | Server Wi-Fi | Model id |
|---|:---:|---|---|---|
| [**Freebox Ultra**](#freebox-ultra) (and Ultra Essentiel) | 2024 | Sold with the Player Pop or an Apple TV 4K | Wi-Fi 7 | `fbxgw9-r1/full` |
| [**Freebox Delta**](#freebox-delta) (and Delta S) | 2018 | Player made with Devialet; the Server holds the alarm hub | Wi-Fi 5 (tri-band) | `fbxgw7-r1/full` |
| [**Freebox Pop**](#freebox-pop) | 2020 | Android TV player (Player Pop) | Wi-Fi 5, 6 (2022 Server) or 7 (2024 Server) | `fbxgw8-r1/full` |
| [**Freebox Revolution**](#freebox-revolution) | 2010 | Black Server designed by Philippe Starck, clock on its front | Wi-Fi 4; Wi-Fi 5 from r3 (2014) | `fbxgw-r…/full` |
| [**Freebox Mini 4K**](#freebox-mini-4k) | 2015 | Small Server, Android TV player | Wi-Fi 4; Wi-Fi 5 on r2 | `fbxgw-r…/mini` |
| [**Freebox One**](#freebox-one) | 2018 | Launched with the Delta; Server identical to the Mini 4K's | Wi-Fi 4 (Wi-Fi 5 on the Player) | `fbxgw-r…/one` |

The model is shown in **Freebox OS**, the Freebox app and, once added, the box's
device page in Home Assistant. Variants share their model's id. Wi-Fi per
[Wikipedia (fr)](https://fr.wikipedia.org/wiki/Freebox).

**Freebox Home devices** (Ultra and Delta): alarm (F-MSEC07A), motion sensors
(F-HAPIR01A), door and window sensors (F-HADWS01A), keyfobs (F-HAKFB01A),
cameras (F-HACAM01A), io-homecontrol shutters and windows, Somfy RTS shutters,
and the boolean outputs of other paired devices.

**Features by model.** ✅ available · ❌ absent · *auto*: depends on the
hardware or the subscription; detected at startup (an absent feature stays
unavailable and is never requested again).

| Feature | Ultra | Delta | Pop | Revolution | Mini 4K | One |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Router, LAN hosts, Wi-Fi, LAN ports, calls, disks | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Freebox Home (alarm, sensors, shutters, cameras) | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| Wi-Fi networks, WPS, schedule · parental filters · port forwards, DMZ, UPnP · shares · downloads · Wake-on-LAN | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Line details: xDSL or fibre, per subscription | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| 4G aggregation | *auto* | ✅ | *auto* | ❌ | *auto* | *auto* |
| Screen brightness · LED strip | *auto* | *auto* | *auto* | *auto* (screen ✅) | *auto* | *auto* |
| DECT / analog phone ring | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Media player: Freebox Players only (not an Apple TV) | *auto* | ✅ | ✅ | *auto* | *auto* | *auto* |

## Installation

Requires Home Assistant 2026.9+ and nothing else: the Freebox API is built
into the code ([`api/`](api) folder), with no external dependency.

- **HACS** (recommended): ⋮ → **Custom repositories**, add
  `https://github.com/echauvet/freebox_home` as an **Integration**, install
  **Freebox Home**, restart Home Assistant.
- **Manually**: copy this repository into `config/custom_components/freebox_home/`
  (`git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home`),
  restart Home Assistant.

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.svg" width="760"
       alt="Three steps: 1. add Freebox Home in Settings, Devices and services; 2. accept the request on the front panel of the Freebox Server or in the Freebox Connect app; 3. grant the permissions in Freebox OS, Access management, Applications">
</p>

1. **Settings → Devices & services → Add integration → Freebox Home**, or accept
   the discovered Freebox. Locally: host `mafreebox.freebox.fr`, port `443`.
2. **Submit**, then accept the request on the Freebox front panel (or in the
   Freebox Connect app).
3. In Freebox OS, **Settings → Access management → Applications**, grant:

   | Permission | Needed for |
   |---|---|
   | *Home automation and alarm* (home) | Freebox Home devices |
   | *Cameras* (camera) | Camera streams and snapshots |
   | *Freebox settings* (settings) | Wi-Fi, reboot; optional Wi-Fi networks, port forwards, shares, screen, 4G |
   | *Calls* (calls) | Missed calls sensor, "mark calls as read" button |
   | *Parental control* (parental)\* | Parental filter switches |
   | *Download manager* (downloader)\* | Download sensors, mode select, `add_download` action |
   | *Freebox Player control* (player)\* | Freebox Player media players |

   \* Only for the optional entities, disabled by default. A missing permission
   makes the command fail with a message naming it.

- **Remotely**: use `api_domain` and `https_port` from
  http://mafreebox.freebox.fr/api_version (e.g. `xxxxxxxx.fbxos.fr`, `44392`).
- A discovered box fills in host and port, and the entry follows its port if it
  changes (it may after a reboot). To change them, **⋮ → Reconfigure**: the token
  is kept, so the box shows no new request.
- The name shown in Freebox OS (the Home Assistant host name) is descriptive
  only: changing it does not invalidate the token. YAML is not supported.

### Your box in detail

#### Freebox Ultra

- Freebox Home (alarm, sensors, shutters, cameras) with the **home** permission;
  the box reboots itself when [io-homecontrol hangs](#rebooting-when-io-homecontrol-hangs).
- Media player for the Player Pop only (an Apple TV 4K is not a Freebox Player).
- The Ultra Essentiel behaves the same.

#### Freebox Delta

- Freebox Home, with the alarm hub in the Server; the box reboots itself when
  [io-homecontrol hangs](#rebooting-when-io-homecontrol-hangs).
- 4G aggregation switch and Devialet Player media player (both disabled by
  default, see [Entities](#entities)).
- The Delta S behaves the same.

#### Freebox Pop

- No Freebox Home: router, network and storage entities only, plus the
  [optional groups](#entities) of the table above.
- Media player for the Player Pop (disabled by default).

#### Freebox Revolution

- No Freebox Home and no 4G aggregation.
- Front screen brightness (number, disabled by default).

#### Freebox Mini 4K

- No Freebox Home; the other features are detected at startup.

#### Freebox One

- No Freebox Home; the other features are detected at startup.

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

- Home automation entities need an Ultra or Delta and the **home** permission.
- Entities are named after their device, plus the entity name when it is not the
  main feature: a shutter is "Kitchen", the download rate "Freebox Server
  Download speed".
- A home device renamed in the Freebox app is renamed in Home Assistant too,
  unless you renamed it in Home Assistant.
- LAN port traffic sensors are disabled by default (one request each, only while
  enabled).
- New home devices and disk partitions appear without a reload; a Freebox
  firmware update shows on the box's device page at the next box state poll.
- Temperatures, fans, rates and line values keep long-term statistics.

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

Shorter intervals react faster but load the box more. Home automation without
alarm sensors is polled every 60 s at least; while the box pushes changes, the
slower rates (5 min home automation, 10 min connected devices) apply when longer
than the option.

> [!WARNING]
> A reboot cuts internet, phone and the alarm link for a few minutes. The
> scheduled reboot is off by default; the io-homecontrol reboot is on, as it
> only acts when the shutters are already out of order.

## How updates work

<p align="center">
  <img src="docs/images/architecture.svg" width="760"
       alt="Architecture: Home Assistant, Freebox Home, one serialized API session, REST polling, WebSocket events, router state, change topics and entities">
</p>

<p align="center">
  <img src="docs/images/update-flow.svg" width="760"
       alt="The Freebox pushes device presence and home events over one WebSocket; the rest is polled one request at a time: alarm and sensors 10 s, alarm state 60 s, box state and LAN ports 2 min, calls and Wi-Fi 5 min, device list 10 min, disks 30 min; after a command, every 3 s for up to 60 s">
</p>

- One serialized API session; entities never poll, they update only when their
  data changes or the box becomes reachable or unreachable.
- **Pushed**: device presence in real time, and home automation changes on boxes
  that push them (checked at each connection).
- **Polled** one request at a time, at the rates above. The full device list is
  read every 30 s when presence is not pushed; the alarm state is also read at
  once when one of its sensors changes.
- **After a command** (shutter, switch, alarm), the device is followed every 3 s
  until it reaches its target or stops changing.

Diagnostics show the current intervals and the events the box pushes.

## Box endurance

Under a steady flow of requests some Freeboxes degrade after a day or two; most
often the **io-homecontrol radio** (Somfy io shutters, Velux...) stops moving
anything while the box still answers, until a reboot. The integration asks the
box as little as possible, and reboots it when the radio hangs.

<p align="center">
  <img src="docs/images/requests-per-hour.svg" width="760"
       alt="Requests per hour: 1,654 in 2.0.0, 544 in 3.3.3 (67 % fewer); home automation list 720 to 360, alarm detail 720 to 60, box state 120 to 60, LAN ports 60 to 30, devices, calls, Wi-Fi and disks 34">
</p>

- **No burst**: one request at a time, at least 0.25 s apart (after a reboot
  the first reads are spread out), each kind of data at its own rate.
- **Pushed, not polled**: device presence comes over the WebSocket, so the full
  device list is read every 10 min only. The WebSocket is up within seconds; an
  event the box refuses costs one immediate reconnection, once: refusals are
  remembered across restarts, and asked again only after a firmware update.
- **No useless request**: alarm detail every 60 s; LAN port traffic only for
  enabled sensors; features the box refuses (RAID, LAN ports, hosts in bridge
  mode, home events) are not asked again.
- **One session, one WebSocket**, reused until expiry and closed on unload. The
  HTTPS connection stays open for 50 s between requests (the box keeps it
  60 s), so the box does not negotiate TLS again for each one.
- **Missing permission**: while the *home* permission is missing, it is checked
  once a minute, not at every poll.
- **Box restarting**: the first request without answer makes the integration
  check the box at once; while it is down, its entities are unavailable and
  only that check runs, every 30 s, until it answers again. The WebSocket
  counts as connected only once the box answers its registration.

Keep intervals at their defaults or longer (lowering one is the first thing to
undo if the box becomes unstable). Home automation at 5 s instead of 10 s about
doubles the load.

### Rebooting when io-homecontrol hangs

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.svg" width="760"
       alt="Flow: a shutter not at its target is told to move and followed every 3 s for up to 60 s. If it moved, failures and issue are cleared. If not, and it is the second failure in a row within an hour, the box is rebooted with a repair issue when the option is on and the box has been up for 6 hours or more; otherwise a repair issue advises a reboot.">
</p>

Two moves in a row within an hour with no reaction: the box is rebooted and a
repair issue tells you (with the option off, the issue only advises a reboot).

- Only moves count: not a shutter already at its target, a stop, or a non
  io-homecontrol device.
- Never within 6 hours of the last boot, so it cannot loop.
- The issue clears as soon as a device reacts again.
- This replaces a nightly reboot automation or **Reboot every N days**. A hang
  is only seen when a shutter is told to move: shutters moved daily reveal it
  within two moves.

| Where | What to look for |
|---|---|
| **Settings → Repairs** | *Freebox rebooted: io-homecontrol was hung*, or *io-homecontrol devices no longer respond* when the option is off |
| Home Assistant log | `io-homecontrol device … did not react to a command`, then `io-homecontrol of Freebox … looks hung: rebooting the box` |
| Diagnostics | `io_homecontrol_hung`, `box_uptime` (seconds since the box booted), `poll_intervals`, `events` |

## Upgrading from 1.x

1.x entries are no longer converted: they stay in *Migration error* with a
repair issue. To **keep entity IDs and history**, install
[2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) first and
restart once (read the 2.0.0 notes of the [changelog](CHANGELOG.md)); or
**start afresh** by deleting the Freebox and adding it again.

The `freebox_home.reboot` action is deprecated (removed with Home Assistant
2027.6): use `button.press` on the box's *Reboot* button.

<details>
<summary><b>Examples</b> (entity IDs depend on your device names)</summary>

```yaml
# Notify when a door opens while the alarm is armed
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
  # Close the shutters at sunset
  - alias: "Close shutters at sunset"
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: cover.close_cover
        target:
          entity_id: [cover.kitchen, cover.living_room]
  # Be told when the internet connection drops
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

# Use the keyfob last action in a template
template:
  - binary_sensor:
      - name: "Alarm armed from the keyfob"
        state: "{{ states('sensor.keyfob_last_action') in ['alarm_1_on', 'alarm_2_on'] }}"
```

```yaml
# Dashboard card with the alarm and the missed calls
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
| **"Reauthentication required"** | Token refused (revoked, or box replaced): open the notification, **Submit**, accept on the front panel. |
| **"Unable to connect"** | Check host and port; `fbxos.fr` needs remote access enabled in Freebox OS. Home Assistant retries on its own. |
| **"Migration error"** after an upgrade | 1.x entry: see [Upgrading from 1.x](#upgrading-from-1x). |
| **Home automation devices missing** | Grant the *home* permission (a repair issue says so): they appear within a minute, no reload. |
| **io-homecontrol shutters no longer move** | The radio is hung: reboot, or let the integration do it ([see above](#rebooting-when-io-homecontrol-hangs)). |
| **Repair: deprecated reboot action** | Replace `freebox_home.reboot` with `button.press` on *Reboot*. |
| **A device does not update** | Device page → ⋮ → *Download diagnostics* (credentials and addresses redacted). |
| **A device was removed from the Freebox** | Its entities become unavailable: delete it from its device page (⋮ → *Delete*). |

**Debug logs**: **Freebox Home → ⋮ → Enable debug logging**, reproduce, then
disable to download the log (or set `custom_components.freebox_home: debug` under
`logger: logs:`). Issues should include the Freebox model and firmware, the Home
Assistant and integration versions, and the relevant log lines.

## Known limitations

- The Freebox alarm has no "night" mode.
- An alarm armed or disarmed outside Home Assistant may take up to 60 s to show,
  unless one of its sensors changes meanwhile.
- Motion and opening sensors are polled every 10 s unless pushed: a shorter
  motion may be missed (the box still triggers the alarm).
- A hung io-homecontrol radio is only noticed when a shutter is told to move.
- Temperatures, fans and LAN ports depend on the model.
- In bridge mode only the router tracker remains.
- Camera streams and snapshots need Home Assistant on the Freebox network, even
  when it reaches the box remotely.
- Turning Wi-Fi off also disconnects Home Assistant if it reaches the box over
  Wi-Fi.

## Removal

1. **Settings → Devices & services → Freebox Home → ⋮ → Delete** (also deletes
   the token and the reboot schedule).
2. Revoke Home Assistant in Freebox OS, **Settings → Access management →
   Applications**.
3. Remove the repository from HACS, or delete
   `config/custom_components/freebox_home/`, then restart Home Assistant.

## A built-in Freebox API: goodbye to the official library

Since 3.4.0, the integration no longer uses `freebox-api`, the official
library of Home Assistant's Freebox integration. It talks to the box
directly, through its own API in the [`api/`](api) folder.

```
Before:  Home Assistant ─▶ freebox_home ─▶ freebox-api (official library) ─▶ box
3.4.0:   Home Assistant ─▶ freebox_home, with its own API (api/) ──────────▶ box
```

### Why drop it

| Problem with the library | Consequence | With `api/` |
|---|---|---|
| Token read and HTTPS set up in Home Assistant's event loop | Blocking calls: its connection had to be rewritten | Done aside, never blocking |
| An error page (box restarting) returned as if it were an answer | It had to be detected and converted | Handled as no answer |
| New token asked as soon as the app version or name changes | Token reading had to be rewritten | The token stays valid (the box binds it to the app only) |
| No WebSocket, no download speed call | Its internals had to be reached | Built into `api/` |
| Box error code only inside the message text | It had to be parsed out of the message | Carried by the error |
| No type hints, deprecated aiohttp settings | Type checking turned off for it, warnings | Fully typed, no warning |
| Few tests, fixes waiting for review | Every fix depended on a new release | Fixes ship with the integration |
| A single installed version, shared with Home Assistant's Freebox integration | Possible version conflicts | Nothing to install |

The integration only uses about sixty requests: writing them directly costs
less than working around the library: about 900 lines including comments,
with no workaround.

### What it changes for you

- **Nothing to redo:** the application token, entities and options are kept.
- **Nothing to install:** the integration has no dependency any more.
- **More reliable:** every request (verb, path, body) is tested against a
  fake box. The tests need no Freebox, so they hold for any model.
- **Debug logs:** they come from `custom_components.freebox_home.api`
  instead of `freebox_api`.

Thanks to `freebox-api`, whose work this builds on. The improvements useful to
everyone were offered back to it
([hacf-fr/freebox-api#1108](https://github.com/hacf-fr/freebox-api/pull/1108)).

## Contributing, credits and license

Bug reports, translations and code are welcome: see
[CONTRIBUTING.md](CONTRIBUTING.md) (architecture, two test suites, checks, adding
a language). The integration follows the Home Assistant
[quality scale](quality_scale.yaml) up to platinum, with every line of code
tested.

The code has four levels:

| Folder | Contents |
|---|---|
| top | Setup, configuration flow, diagnostics and the platforms (sensor, cover, alarm…), which Home Assistant requires there |
| [`box/`](box) | Everything that talks to the box: session, router, home automation, WebSocket, optional features |
| [`api/`](api) | The Freebox OS API, built into the integration (no `freebox-api` dependency): login, token, requests, WebSocket; no Home Assistant code |
| [`logic/`](logic) | Pure decisions (intervals, node reading, io-homecontrol health…), tested without Home Assistant |

Each folder's README lists its files, and the
[Where to look](CONTRIBUTING.md#where-to-look) table goes from a task (fix an
entity, change an interval, follow a failing request…) to the file to open.

Based on the Home Assistant core Freebox integration, extended with Freebox Home
support. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) and
[@echauvet](https://github.com/echauvet). Released under the
[Apache License 2.0](LICENSE).

<sub>Freebox is a trademark of Free SAS. This project is not affiliated with or
endorsed by Free; the illustrations are drawn for this README.</sub>
