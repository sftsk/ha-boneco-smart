# BONECO SMART for Home Assistant

Control a BONECO SMART humidifier/air washer directly over your home Wi-Fi using Tuya LAN protocol 3.5. Keep its existing BONECO SMART app pairing. No Tuya account, MQTT broker, cloud service, or emulator is used during normal operation.

**Confirmed working:**
- **H700 SMART** — the original target device.
- **W400 SMART** — confirmed working against a physical unit (see [issue #2](https://github.com/sftsk/ha-boneco-smart/issues/2)). The W400 does not report air quality (DP 118), so the Air quality level sensor shows `unknown`. Other readings and controls remain available.

Other BONECO SMART models likely share the same Tuya data-point schema and may work too, but have not been tested.

This is an unofficial community integration, unaffiliated with BONECO. Tested with Home Assistant **2026.10.4**; the package requires Home Assistant 2026.10 or newer.

## Install

Through HACS or Home Assistant's built-in Marketplace:

1. Add `https://github.com/sftsk/ha-boneco-smart` as a custom integration repository.
2. Find **BONECO SMART (H700 / W400)** and download it.
3. Restart Home Assistant.
4. Open **Settings → Devices & services → Add integration**, search for **BONECO SMART**, and enter your device's IP address, device ID, and local key.

For later releases, install the offered update and restart Home Assistant. Your saved device configuration is retained.

## Manual install

Download a source archive from [Releases](https://github.com/sftsk/ha-boneco-smart/releases), extract it, and copy `custom_components/boneco_smart` into your Home Assistant configuration directory. The resulting path should be `/config/custom_components/boneco_smart/manifest.json`. Restart Home Assistant and add the integration through Settings as above.

## Device credentials

Setup requires the device's LAN address, Tuya device ID, and **16-byte local key**. The integration checks the connection before saving the entry. Credentials are entered locally in Home Assistant and are never sent to this repository.

The device ID shown by the BONECO app is not the local key. Obtaining the key is a separate setup step; this integration does not extract credentials or provide a cloud login. If preserving your current app pairing matters, do not reset the device or pair it with another app just to obtain a key. Re-pairing may replace its current key and app pairing. See the discussion in [issue #1](https://github.com/sftsk/ha-boneco-smart/issues/1) for one way this has been done while keeping the BONECO SMART app pairing intact.

Home Assistant stores the key in its configuration storage. Protect backups and do not post the key or account sessions in GitHub issues. No real device credentials are included in this repository.

## Controls and readings

| Entity | Function |
| --- | --- |
| Humidifier | Power; target humidity 30–70% in steps of 5%; Custom, Auto, Baby, and Sleep presets |
| Function | Humidifier, Purifier, or Hybrid |
| Fan level | Native device level 0–6; changing this also selects Custom preset |
| Humidity | Current relative humidity |
| Temperature | Current temperature in °C |
| Air quality level | BONECO's proprietary 0–8 reading; it is not a standard AQI or PM2.5 measurement. Not reported by the W400 SMART. |
| Low water | Turns on when the device reports that it is out of water |
| Needs cleaning | Turns on when the device reports its cleaning reminder |
| Reset cleaning | Press after cleaning to reset the reminder. Available when the device reports a boolean cleaning reset field (DP 116). |

Home Assistant displays whole-number targets from 30% to 70%, including values set by other LAN clients. New targets use 5% steps because the BONECO app can display intermediate values incorrectly.

Status refreshes every 30 seconds and immediately after a command. Automatic presets may manage the fan themselves. A command reads back the reported state; the integration does not assume that a requested value was applied.

## Change the IP address

Open **Settings → Devices & services → BONECO SMART**. On the device’s integration entry, open **⋮ → Reconfigure**. The form shows the saved IP address or hostname, even when the device is offline.

Enter the new address and submit. Home Assistant checks the connection using the saved device ID and local key. If the check succeeds, it updates the same entry and reloads it automatically. Your entity IDs and automations stay the same. If the check fails, the saved address stays unchanged.

## Connection problems

- Give the device a DHCP reservation in your router so its address stays stable.
- Home Assistant must reach the device on TCP port 6668. VLAN or guest-network isolation can prevent this.
- If setup or commands time out, close the BONECO app and retry. Some Tuya firmware limits simultaneous LAN clients.
- Do not reset or re-pair the device to troubleshoot this integration. For a new IP address, use **Reconfigure**. If the local key changes, remove the entry and add it again with the new key.
- The BONECO app can continue to use its existing pairing. This integration does not change the device's own cloud connection or firewall rules.

## Verification and development

Tested on Home Assistant **2026.10.4**, Python **3.14.10**, and TinyTuya **1.20.0**. Automated tests cover setup, service-to-data-point mappings, maintenance alerts, command validation, socket cleanup, offline recovery, and duplicate configuration. GitHub Actions runs the tests, HACS validation, and hassfest on pushes and pull requests.

The client has successfully read and controlled a physical H700 SMART and a physical W400 SMART over their LAN connection.

For development, in a separate Python 3.14 virtual environment:

```sh
python -m pip install pytest-homeassistant-custom-component==0.13.375 habluetooth==9.0.0 tinytuya==1.20.0
python -m pytest -q
```

`device-schema.json` contains the verified H700 SMART device schema, and `tests/status.json` contains a sanitized status fixture. The integration uses [TinyTuya](https://github.com/jasonacox/tinytuya) for the encrypted LAN protocol and the [Home Assistant humidifier API](https://contributors.home-assistant.io/core/entities/humidifier/).

To publish an update, change the version in `custom_components/boneco_smart/manifest.json`, run the tests, push the commit, then create a matching GitHub release such as `v0.1.3`.

## Remove

Remove the integration from **Settings → Devices & services**, then remove its download and restart Home Assistant. For a manual installation, delete `/config/custom_components/boneco_smart` after removing the integration entry.

## License

[MIT](LICENSE). The included generic integration icon is original project artwork, not the BONECO logo.
