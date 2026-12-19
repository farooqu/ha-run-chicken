<div align="center">

# 🐔 ha-run-chicken 🐔

Home Assistant integration for the Run‑Chicken Automatic Chicken Door

</div>

## 🐔 Overview

`ha-run-chicken` is a custom Home Assistant component to control [Run‑Chicken](https://run-chicken.com/doors/t50/) automatic chicken coop doors via Bluetooth.
It has been tested with the T50 model (Bluetooth version) but should work with other Run‑Chicken Bluetooth models. The GIANT model is also supported; the door model is detected automatically from its Bluetooth advertisement.

This is a local push integration — it communicates directly with the door via Bluetooth and does not require cloud access or an internet connection.

### ⚠️ Note: This has only been tested by me, and will likely have bugs. Please report bugs so it can be improved!

## ✅️ Features

- Open and close control
- Report current door state (push)
- Battery level (%), battery voltage (idle and under motor load)
- Next opening/closing times, automation modes and anti-pinch status (T-50 FW 1.2.x)
- Local Bluetooth communication (no cloud required)

### 🤷‍♂️ Not available:
- Temperature: the app shows weather for the configured location; the door has no temperature sensor.
- Brightness: the door evaluates its light sensor internally and does not report a value.

### ⛔️ Out of Scope:
- Updating built-in schedule (e.g. automatic opening at sunrise)

Use the Run-Chicken app to set these schedules, or disable them in the app and use a Home Assistant automation instead.


## 📋️ Requirements

- A compatible Run‑Chicken door (tested on T50 with Bluetooth)
- A host with working Bluetooth (BLE) near the coop. Using a [Bluetooth Proxy](https://esphome.io/components/bluetooth_proxy/) is **highly recommended**

## 🚀 Installation

### Home Assistant 2026.12.2 Marketplace

[![Open farooqu/ha-run-chicken in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=farooqu&repository=ha-run-chicken&category=integration)

1. Go to **Settings → Marketplace → Add from link**. Connect GitHub when prompted.
2. Enter `https://github.com/farooqu/ha-run-chicken`. If asked for a type, select **Integration**.
3. Open **Run-Chicken**, select **Install**, and restart Home Assistant when prompted. Marketplace installs the fork's default branch source while the fork has no GitHub releases; no ZIP release is needed.

If you already use Run-Chicken, back up Home Assistant and your current `custom_components/run_chicken` folder first. If Marketplace reports that the upstream repository owns `run_chicken`, remove that repository's installation without deleting the door's integration entry in **Devices & Services**. Both versions use the same domain and Bluetooth address so the existing entry, device and cover entity can be reused. Do not add the door again.

For a manual install, replace `<config>/custom_components/run_chicken` with the entire `custom_components/run_chicken` folder from this fork, then restart Home Assistant. Do not merge the two folders.

### Rollback

Uninstall the fork in Marketplace if it manages the files, then restore the previous `custom_components/run_chicken` folder from your backup (or reinstall the previous repository version). Keep the existing Run-Chicken entry in **Devices & Services**, restart Home Assistant, and check the original cover. Fork-only sensors will stop updating; reinstalling the old integration does not alter the door's built-in schedule.

## 🛠️ Setup

After installation and restart, if you don't already have a Run-Chicken entry:

1. Go to Settings → Devices & Services → Add Integration.
2. Search for "Run‑Chicken".
3. Follow the on‑screen steps to pair with your door over Bluetooth.

Notes:
- Keep the door powered and within Bluetooth range during setup.
- If your host has multiple Bluetooth adapters, you may need to ensure the correct adapter is enabled for Home Assistant.

## 🔋 Battery & Connection

The integration reports estimated battery percentage (alkaline 2× AA), idle voltage and voltage under motor load, when the door provides that reading. The voltage scale was calibrated on two T-50 doors.

By default the integration keeps a persistent Bluetooth connection, so state changes arrive instantly. Under **Settings → Devices & Services → Run‑Chicken → Configure** you can turn that off:

- **Poll only after scheduled opening/closing** (default when not persistent): connects about 3 minutes after each time the door reports. The door's own schedule still drives movement; Home Assistant only checks the result. If the door reports no schedule, the integration checks about once a day. A failed check retries after about 15 minutes.
- Turn scheduled polling off to use a fixed **Poll interval** of 5–60 minutes (default 15). This is useful for firmware that does not report the schedule.

Use the existing cover's **Open** and **Close** controls at any time. Run `homeassistant.update_entity` on that cover for an on-demand state and battery refresh. A failed read shows the cover position as unknown until confirmed by a later read or notification. You can still send a command to reconnect; sending a command by itself does not confirm the door moved.

Every Bluetooth connection makes the door play a short tune and light its blue LED (on connect and again on disconnect), so fewer connections are kinder to both the batteries and the neighbours. Commands without a persistent connection take about 2 seconds to reach the door.

## 🐞 Debugging / Reporting Bugs

Because this integration has only been tested on a few doors, it's a huge help to capture the raw Bluetooth traffic when something doesn't work — especially on door models other than the T50.

To record it:

1. Go to **Settings → Devices & Services → Run‑Chicken → Configure**.
2. Turn on **"Record raw door data to a file"** and submit. The integration reloads automatically.
3. Reproduce the issue (open/close the door, wait for a state update, etc.).
4. Find the log file in your Home Assistant config folder, named `run_chicken_<address>.log` (e.g. `run_chicken_aabbccddeeff.log`). You can retrieve it with the File Editor or Samba add-on, or from the host shell under `/config`.
5. For Bluetooth or door model problems that also affect upstream, attach the file to an [upstream GitHub issue](https://github.com/bkanuka/ha-run-chicken/issues). **Turn the option back off** when you're done — it keeps appending while enabled.

Each line is a single message, formatted as `<UTC timestamp> <RX|TX> <base64 payload>`, where `RX` is data received from the door and `TX` is data sent to it. The bytes are base64-encoded so the file stays plain text and safe to paste.

## ✔️ To-Do

- [x] Open / Close control and reporting
- [x] Battery level reporting
- [ ] Additional diagnostics and improved pairing UX

## ⚖️ MIT License

This project is licensed under the MIT License. See `LICENSE` for details.

## 🫶 Acknowledgements

- Based on [bkanuka/ha-run-chicken](https://github.com/bkanuka/ha-run-chicken), with battery, schedule and on-demand polling work by [Sandy in upstream PR #61](https://github.com/bkanuka/ha-run-chicken/pull/61).
- Inspired by the Home Assistant integration blueprint and community examples
- Not affiliated with or endorsed by Run‑Chicken; all trademarks are the property of their respective owners
