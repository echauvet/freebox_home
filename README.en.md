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
  <img src="docs/images/highlights.svg" width="760"
       alt="Device presence in real time; Freebox alarm with sensors and keyfobs; io-homecontrol and RTS shutters, cameras; the router: connection, ports, disks, Wi-Fi and calls; self-healing: the box is rebooted when io-homecontrol hangs">
</p>

<p align="center">
  <a href="#supported-boxes"><img src="docs/images/nav-boxes.svg" width="240" alt="Supported boxes: which Freebox?"></a>
  <a href="#installation"><img src="docs/images/nav-install.svg" width="240" alt="Installation: with HACS or by hand"></a>
  <a href="#configuration"><img src="docs/images/nav-configuration.svg" width="240" alt="Configuration: authorize Home Assistant"></a>
  <br>
  <a href="#entities"><img src="docs/images/nav-entities.svg" width="240" alt="Entities: what you get"></a>
  <a href="#how-do-i"><img src="docs/images/nav-faq.svg" width="240" alt="How do I…? Frequent questions"></a>
  <a href="#troubleshooting"><img src="docs/images/nav-troubleshooting.svg" width="240" alt="Troubleshooting: problems and fixes"></a>
</p>

## Supported boxes

<p align="center">
  <img src="docs/images/supported-boxes.svg" width="760"
       alt="Supported Freeboxes: Delta with Freebox Home; Ultra, Pop, Revolution, Mini 4K and One without. Every model: router, network, storage, Wi-Fi, parental control, port forwarding, Wake-on-LAN, shares, downloads.">
  <br><sub>Boxes drawn for this README, after their real shapes and colours.</sub>
</p>

To see them in photos: [Freebox Ultra on free.fr](https://www.free.fr/freebox/freebox-ultra)
· [every Freebox on Wikipedia](https://fr.wikipedia.org/wiki/Freebox) (in French).

| Your box | Released | How to recognise it |
|---|:---:|---|
| **Freebox Ultra** (and Ultra Essentiel) | 2024 | Comes with the Player Pop or an Apple TV 4K |
| **Freebox Delta** (and Delta S) | 2018 | Player designed with Devialet; the server holds the alarm unit |
| **Freebox Pop** | 2020 | Android TV player (Player Pop) |
| **Freebox Revolution** | 2010 | Black server designed by Philippe Starck, clock on the front |
| **Freebox Mini 4K** | 2015 | Small server, Android TV player |
| **Freebox One** | 2018 | A single box (server and player together), display on the front. Service ended by Free in late 2025 |

The model is also shown in Freebox OS, in the Freebox app and, once the box is
added, on its page in Home Assistant.

**What you get with your box.** ✅ yes · ❌ no · *auto*: depends on your
hardware or plan, detected automatically.

| Feature | Ultra | Delta | Pop | Revolution | Mini 4K | One |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Router, network devices, Wi-Fi, calls, disks | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Freebox Home: alarm, sensors, shutters, cameras | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ |
| Wi-Fi networks, parental control, port forwarding, shares, downloads, waking devices | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Line details (ADSL/VDSL or fibre) | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| 4G backup | *auto* | ✅ | *auto* | ❌ | *auto* | *auto* |
| Box screen brightness | *auto* | *auto* | *auto* | ✅ | *auto* | *auto* |
| Ringing the phones | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Freebox Player (not the Apple TV) | *auto* | ✅ | ✅ | *auto* | *auto* | *auto* |

**Freebox Home** (Delta only): alarm, motion and opening sensors, keyfobs,
cameras, io-homecontrol shutters and windows (Somfy io, Velux…), Somfy RTS
shutters and paired plugs or relays. The Security Pack does not exist
on the Ultra; the Qiara alarm offered instead goes through its own app, not
through the Freebox, so it does not show here.

## Installation

You need Home Assistant 2026.9 or later; nothing else to install.

- **With HACS** (recommended): ⋮ menu → **Custom repositories**, add
  `https://github.com/echauvet/freebox_home` as an **Integration**, install
  **Freebox Home**, then restart Home Assistant.
- **By hand**: copy this repository into `config/custom_components/freebox_home/`,
  then restart Home Assistant.

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.svg" width="760"
       alt="Three steps: 1. add Freebox Home in Settings, Devices and services; 2. accept the request on the Freebox Server screen or in the Freebox Connect app; 3. grant the permissions in Freebox OS, Access management, Applications">
</p>

1. **Settings → Devices & services → Add integration → Freebox Home**, or
   accept the Freebox found automatically. At home: host
   `mafreebox.freebox.fr`, port `443`.
2. Accept the request on the Freebox screen (or in the Freebox Connect app).
3. In Freebox OS, **Freebox settings → Access management → Applications**, tick
   for Home Assistant:

   | Permission | For |
   |---|---|
   | Home automation and alarm | The alarm, sensors and shutters |
   | Cameras | The camera images |
   | Freebox settings | Wi-Fi, reboot and the optional settings |
   | Calls | Missed calls |
   | Parental control\* | Parental filters |
   | Download manager\* | Downloads |
   | Freebox Player control\* | Freebox Players |

   \* Only if you enable these entities, disabled at first.

**From outside your home**: open http://mafreebox.freebox.fr/api_version and
use `api_domain` as host and `https_port` as port (e.g. `xxxxxxxx.fbxos.fr` and
`44392`).

To change the host or port later: **⋮ → Reconfigure**; the box does not ask
for a new authorization.

## Entities

<p align="center">
  <img src="docs/images/entity-map.svg" width="760"
       alt="Entity map: router, Freebox Home, network and storage produce sensors, the alarm, shutters, cameras, trackers, LAN ports, disks and RAIDs">
</p>

| Type | What you get |
|---|---|
| Alarm | The Freebox alarm: away, home, disarmed; optional code |
| Sensors | Temperatures, fans, connection and speeds, missed calls, disk space, batteries, last keyfob button; ADSL/VDSL or fibre line\*, downloads\* |
| Detectors | Motion, door or window open, tampering, network cables plugged in, failing disks |
| Shutters | io-homecontrol shutters with position, shown opening or closing while they travel ([limitation with the remote](#known-limitations)); RTS shutters (up, down, stop) |
| Cameras | Live video and snapshots |
| Presence | The devices connected to your Freebox |
| Buttons | Reboot the Freebox, mark calls as read; ring the phones\*, WPS\*, wake a device\* |
| Switches | Wi-Fi, plugs and relays; Wi-Fi networks\*, parental control\*, port forwarding\*, shares\*, 4G backup\*… |
| Players | Freebox Players\*: state, volume, playback |
| Settings | Screen brightness\*, download mode\* |

\* Disabled at first: enable the ones you need, the box is only asked about
them.

- New Freebox Home devices appear on their own.
- A device renamed in the Freebox app is renamed in Home Assistant too, unless
  you renamed it in Home Assistant.
- The `freebox_home.add_download` action adds a download from a link.

## Options

**Settings → Devices & services → Freebox Home → Configure.**

- **Alarm code**: asked to arm and disarm, if you set one.
- **Update pace** of each kind of data (alarm and sensors, connected devices,
  box state…). The defaults suit most cases: shorter reacts faster but tires
  the box.
- **Automatic reboot** when io-homecontrol shutters stop responding (on), or
  every N days at a set time (off).

> [!WARNING]
> A reboot cuts the internet, the phone and the link with the alarm for a few
> minutes.

## How do I…?

**Arm or disarm the alarm?** With the alarm entity (away, home, disarmed),
for instance in an *Alarm panel* card ([example](#examples)). To require a
code: [Options](#options).

**Know who is home?** Every device connected to the Freebox has a *Presence*
entity: "Home" while it is connected. Assign your phone's one to your person in
**Settings → People**.

**Close the shutters automatically, get notified of an open door or an internet
outage?** Copy the ready-made automations from the [Examples](#examples).

**Enable the guest Wi-Fi, parental control, downloads…?** These entities are
disabled at first. **Settings → Devices & services → Freebox Home → Entities**,
pick it, then ⚙ → *Enabled*. Also tick the matching permission in Freebox OS
([Configuration](#configuration)).

**Reboot the Freebox?** *Reboot* button on the Freebox page, or let the
integration do it when the shutters stop responding ([Options](#options)).

**Reach the Freebox from elsewhere, or change its address?** On the
**Freebox Home → ⋮ → Reconfigure** page; see also
[Configuration](#configuration) for the remote host and port.

**Add a download to the Freebox?** The `freebox_home.add_download` action with
the Freebox and the link, from **Developer tools → Actions** or an automation.

**Remove the integration?** See [Removal](#removal).

## Gentle on the box

Asked questions non-stop, some Freeboxes tire after a day or two: most often,
io-homecontrol shutters stop moving while the box still answers. So the
integration asks as little as possible:

- the box itself reports devices arriving or leaving, without being asked;
- one question at a time, each at its own pace;
- nothing is asked for disabled entities or features the box does not have;
- when the box restarts, its entities go unavailable, then come back as soon
  as it answers;
- if only the home automation part stops answering, only its entities go
  unavailable.

Keep the default paces: shortening one is the first thing to undo if the box
becomes unstable.

### Reboot when the shutters stop responding

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.svg" width="760"
       alt="A shutter gets an order and does not move; if two shutters in a row, or the same one three times, fail within an hour: the box is rebooted and an alert tells you; otherwise an alert advises rebooting it.">
</p>

If two io-homecontrol shutters in a row, or the same one three times, ignore an
order within an hour, the integration reboots the box and tells you in
**Settings → Repairs**. With the option off, the alert only advises rebooting
it.

- Never twice in a row: not within 6 hours after a start.
- The alert goes away as soon as a shutter reacts again.
- This replaces a nightly reboot automation.

## Examples

<details>
<summary><b>Automations and a card</b> (entity names depend on your devices)</summary>

```yaml
# Get notified when a door opens while the alarm is armed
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
  # Get notified when the internet connection drops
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

```yaml
# Dashboard card with the alarm and missed calls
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

| Problem | What to do |
|---|---|
| **Home Assistant asks for a new authorization** | The authorization was removed or the box replaced: open the notification, submit, accept on the box screen. |
| **Cannot connect** | Check the host and port; from outside, remote access must be enabled in Freebox OS. Home Assistant retries on its own. |
| **No alarm or shutters** | Tick the *Home automation and alarm* permission (an alert reminds you): they appear within a minute. |
| **io-homecontrol shutters no longer move** | Reboot the box, or let the integration do it ([see above](#reboot-when-the-shutters-stop-responding)). |
| **Alert: false shutter positions** | The box reports a position the shutter never moved to: reboot the box when it suits you. The integration does not do it for this. |
| **"Migration error" after an update** | Your setup dates from 1.x: install [2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) first to keep your history, or delete and add the Freebox again. |
| **A device does not update** | On its page: ⋮ → *Download diagnostics* (your identifiers are masked), and attach them to your report. |
| **A device was removed from the Freebox** | Delete it from its page (⋮ → *Delete*). |

**To report a problem**: on the **Freebox Home → ⋮** page, enable debug
logging, reproduce the problem, then disable it to download the log. Give your
Freebox model and the Home Assistant and integration versions.

## Known limitations

- The Freebox alarm has no "night" mode.
- An alarm armed or disarmed outside Home Assistant can take up to a minute to
  show.
- A very short motion may not show in Home Assistant (the alarm still goes
  off).
- An io-homecontrol shutter moved by its remote may keep a wrong position in
  Home Assistant: the Freebox does not always report these moves, or only in
  part. Do not rely on this position in an automation.
- Cameras only show if Home Assistant is at home, on the Freebox network.
- If Home Assistant reaches the box over Wi-Fi, turning Wi-Fi off cuts it too.

## Removal

1. **Settings → Devices & services → Freebox Home → ⋮ → Delete**.
2. In Freebox OS, **Freebox settings → Access management → Applications**,
   remove Home Assistant.
3. Remove the repository from HACS (or delete
   `config/custom_components/freebox_home/`), then restart Home Assistant.

## Contributing, credits and license

Since 3.4, the integration talks to the Freebox directly, with no external
library ([technical details](api/README.md)).

Reports, translations and code are welcome: see
[CONTRIBUTING.md](CONTRIBUTING.md), which also describes how the code is
organised. The integration reaches the platinum level of Home Assistant's
[quality scale](quality_scale.yaml), and every line of code is tested.

Based on Home Assistant's Freebox integration, extended to Freebox Home.
Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) and
[@echauvet](https://github.com/echauvet). Released under the
[Apache 2.0 license](LICENSE).

<sub>Freebox is a trademark of Free SAS. This project is neither affiliated
with nor endorsed by Free; the illustrations are drawn for this README.</sub>
