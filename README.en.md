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

| Feature | Delta | Ultra, Pop, Revolution, Mini 4K, One |
|---|:---:|:---:|
| Router, network devices, Wi-Fi, calls, disks | ✅ | ✅ |
| Parental control, port forwarding, shares, downloads | ✅ | ✅ |
| **Freebox Home**: alarm, sensors, shutters, cameras, plugs | ✅ | ❌ |
| ADSL/VDSL or fibre line, 4G backup, box screen, phones, Freebox Player | *auto* | *auto* |

*auto*: detected from your hardware and plan. The Qiara alarm of the Ultra does
not go through the Freebox, so it does not show here.

## Installation

You need Home Assistant 2026.9 or later.

- **With HACS** (recommended): ⋮ → **Custom repositories**, add
  `https://github.com/echauvet/freebox_home` as an **Integration**, install
  **Freebox Home**, then restart Home Assistant.
- **By hand**: copy this repository into `config/custom_components/freebox_home/`,
  then restart Home Assistant.

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.svg" width="760"
       alt="Three steps: 1. add Freebox Home in Settings, Devices and services; 2. accept the request on the Freebox Server screen or in the Freebox Connect app; 3. grant the permissions in Freebox OS, Access management, Applications">
</p>

1. **Settings → Devices & services → Add integration → Freebox Home**. At home:
   host `mafreebox.freebox.fr`, port `443`.
2. Accept the request on the Freebox screen or in the Freebox Connect app.
3. In Freebox OS, **Freebox settings → Access management → Applications**, give
   Home Assistant the permissions you need:

   | Permission | For |
   |---|---|
   | Home automation and alarm | The alarm, sensors and shutters |
   | Cameras | The camera images |
   | Freebox settings | Wi-Fi, reboot, settings |
   | Calls | Missed calls |
   | Parental control and profiles, downloads, Freebox Player | The matching entities, if you enable them |

**From outside**: open http://mafreebox.freebox.fr/api_version and use
`api_domain` as host and `https_port` as port.

## Entities

<p align="center">
  <img src="docs/images/entity-map.svg" width="760"
       alt="Entity map: router, Freebox Home, network and storage produce sensors, the alarm, shutters, cameras, trackers, LAN ports, disks and RAIDs">
</p>

| Type | What you get |
|---|---|
| Alarm | Away, home, disarmed; optional code |
| Sensors | Temperatures, fans, speeds, missed calls, disks, batteries, keyfobs; line\*, downloads\* |
| Detectors | Motion, opening, tampering, network cables, failing disks |
| Shutters | io-homecontrol (Somfy io, Velux…) with position; Somfy RTS without |
| Cameras | Live video and snapshots |
| Presence | The devices connected to the Freebox |
| Buttons | Reboot, mark calls as read; ring the phones\*, WPS\*, wake a device\* |
| Switches | Wi-Fi, plugs and relays; Wi-Fi networks\*, parental control\*, port forwarding\*, shares\*, 4G backup\*… |
| Players and settings | Freebox Players\*, screen brightness\*, download mode\* |

\* Disabled at first: the box is only asked about those you enable.

The box is asked as little as possible: every 10 seconds while the alarm is
armed, every minute otherwise. To read a shutter or a sensor at once, use the
`homeassistant.update_entity` action.

## Options

**Settings → Devices & services → Freebox Home → Configure**: alarm code,
update pace and automatic reboot.

**Keep the default paces**: asked too often, some Freeboxes become unstable
after a day or two, and io-homecontrol shutters stop moving.

### Reboot when the shutters stop responding

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.svg" width="760"
       alt="A shutter gets an order and does not move; if two shutters in a row, or the same one three times, fail within an hour: the box is rebooted and an alert tells you; otherwise an alert advises rebooting it.">
</p>

If two io-homecontrol shutters in a row, or the same one three times, ignore an
order within an hour, the box is rebooted and an alert tells you. Never within
6 hours after a start. On by default; when off, the alert only advises a reboot.

> [!WARNING]
> A reboot cuts the internet, the phone and the link with the alarm for a few
> minutes.

## How do I…?

| You want to… | Do this |
|---|---|
| Know who is home | Assign your phone's *Presence* to your person: **Settings → People** |
| Enable a disabled entity | **Freebox Home → Entities**, pick it, then ⚙ → *Enabled*; also give the permission in Freebox OS |
| Change the host or port | **Freebox Home → ⋮ → Reconfigure** |
| Add a download | `freebox_home.add_download` action with a link |
| Automate | Start from the examples below |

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
| **New authorization requested** | Open the notification, submit, then accept on the box screen. |
| **Cannot connect** | Check the host and port; from outside, enable remote access in Freebox OS. |
| **No alarm or shutters** | Give the *Home automation and alarm* permission. |
| **io-homecontrol shutters no longer move** | Reboot the box. |
| **Alert: false shutter positions** | Reboot the box when it suits you. |
| **"Migration error"** | From a 1.x, install [2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) first, or delete and add the Freebox again. |

**To report a problem**, attach the diagnostics (device page → ⋮ → *Download
diagnostics*), your Freebox model and your Home Assistant and integration
versions.

## Known limitations

- **io-homecontrol shutter moved by its remote**: its position may stay wrong,
  as the Freebox does not always report these moves. Read it again with
  `homeassistant.update_entity`, and do not rely on it in an automation.
- With the alarm disarmed, a door or a motion can take a minute to show.
- An alarm armed or disarmed outside Home Assistant can take a minute to show;
  it has no "night" mode.
- A very short motion may not show (the alarm still goes off).
- Cameras need Home Assistant to be on the Freebox network.

## Removal

Delete **Freebox Home** in **Devices & services**, remove Home Assistant from
the applications in Freebox OS, then remove the repository from HACS and restart
Home Assistant.

## Contributing, credits and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Based on Home Assistant's Freebox
integration. Maintainers: [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) and
[@echauvet](https://github.com/echauvet). [Apache 2.0 license](LICENSE).

<sub>Freebox is a trademark of Free SAS. This project is neither affiliated
with nor endorsed by Free; the illustrations are drawn for this README.</sub>
