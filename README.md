# Rustatio for Home Assistant

A lightweight Home Assistant custom integration for
[Rustatio](https://github.com/takitsu21/rustatio).

It exposes aggregate Rustatio statistics through local polling. Each server has
its own Home Assistant service device and shares one refresh across its
entities every 30 seconds.

Requires Home Assistant **2026.1.0** or newer. When selecting a published version
in HACS, check the minimum declared by that release.

## Entities

Each configured server exposes ten entities. Distinct device names help identify
servers.

| Entity | Meaning |
| --- | --- |
| Connected | Whether the latest Rustatio API refresh succeeded |
| Managed torrents | Number of torrents currently managed by Rustatio |
| Running torrents | Managed torrents currently in the `running` state |
| Torrents with tracker errors | Managed torrents with a tracker error or an invalid tracker flag |
| Torrent files in watch folder | Number of `.torrent` files detected by the watch service |
| Simulated upload rate | Sum of current Rustatio simulated upload rates |
| Simulated download rate | Sum of current Rustatio simulated download rates |
| Total torrent size | Sum of the sizes of all managed torrents |
| Simulated uploaded | Sum of Rustatio cumulative simulated uploaded counters |
| Simulated downloaded | Sum of Rustatio cumulative simulated downloaded counters |

### Managed torrents attributes

The **Managed torrents** sensor also exposes aggregate diagnostic context:

```yaml
torrent_states:
  running: 1
  stopped: 62

torrent_sources:
  watch_folder: 63
```

State and source labels come from Rustatio. The watch folder can contain more
files than Rustatio has loaded as managed torrents.

### Torrent files in watch folder attributes

The **Torrent files in watch folder** sensor also exposes:

```yaml
loaded_torrent_files: 63
watch_enabled: true
watch_folder: /torrents
auto_start: false
```

`loaded_torrent_files` is deliberately an attribute instead of another sensor:
it is useful diagnostic context without adding another entity.

Home Assistant displays these attribute labels in English and French. Templates
and automations use the attribute keys shown above.

## Units

Rustatio returns cumulative data sizes as bytes. The integration keeps bytes as
the native Home Assistant value so the source value remains exact.

Suggested display units are:

- **Total torrent size**: TB
- **Simulated uploaded**: GB
- **Simulated downloaded**: GB

Home Assistant performs the display conversion and users remain free to choose a
different compatible unit in the entity settings.

Rustatio defines its current transfer rates in **KB/s**, so the rate sensors use
Home Assistant's `kB/s` data-rate unit.

## Why "simulated"?

Rustatio's upload/download counters and rates describe the transfer statistics
it simulates/announces. They are not measurements of actual network traffic.

The entity names make that distinction explicit.

## Installation with HACS

Add this repository to HACS as a custom integration:

1. Open **HACS**.
2. Open the menu and choose **Custom repositories**.
3. Add:

   ```text
   https://github.com/r-jean-pierre/home-assistant-rustatio
   ```

4. Select the category **Integration**.
5. Find **Rustatio** in HACS and download it.
6. Restart Home Assistant.
7. Configure the server in Home Assistant using the steps below.

## Manual installation

Copy:

```text
custom_components/rustatio
```

to:

```text
/config/custom_components/rustatio
```

Restart Home Assistant, then configure the server.

## Configure a server

Open **Settings → Devices & services**:

- **Supervisor:** Start the Rustatio App and confirm the discovered integration.
  Supply the API token if Rustatio requires one. Use **Open Web UI** on the
  App page to open Rustatio through Ingress. The integration uses a separate
  internal API address for polling.
- **Standalone:** Choose **Add integration → Rustatio** and enter its HTTP or
  HTTPS base URL. Include any reverse proxy prefix and omit the API endpoint,
  credentials, query and fragment. **Visit** on the device page opens the
  configured URL directly, so it must also be reachable from your browser.

Repeat setup for each standalone server you want to monitor.

## Authentication

Enter Rustatio's `AUTH_TOKEN` when authentication is enabled, or leave the field
blank when it is disabled. Saved tokens are never prefilled.

- Use **Reconfigure** on the integration entry to change its URL or token. A blank
  token keeps the saved token for the same URL. When changing the URL with a
  saved token, enter the token for the new server or select the option to clear it.
- If Rustatio rejects the saved token, Home Assistant prompts for
  reauthentication. Enter the replacement token or leave the field blank if
  authentication has been disabled.

## Diagnostics

Download diagnostics from the Rustatio integration entry in Home Assistant.
The Rustatio section includes only aggregate counts and status flags. It
excludes tokens, server URLs, private addresses, local paths, and raw API
messages.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Discovery is missing | Confirm the App is running and check for an existing Rustatio entry before adding another. |
| Connection fails or **Connected** is off | Check that Rustatio is running and that Home Assistant can reach its API. Review the integration entry and Home Assistant logs. Sensors become unavailable when polling fails. |
| API response is unexpected | Check that the base URL points to Rustatio, without an appended `/api` or an Ingress URL. A reverse proxy must pass both Rustatio API endpoints through. |
| The API token is rejected | Check `AUTH_TOKEN` on the server and follow the reauthentication prompt or use **Reconfigure**. |
| The browser cannot open **Visit** | Check reachability from the browser. For Supervisor, use **Open Web UI** on the App page. |

When reporting a problem, include the integration and Home Assistant versions,
the symptom and relevant diagnostics. Review the full download before sharing
because Home Assistant can add system metadata around the Rustatio section.

## Scope and development

The integration exposes aggregate monitoring only. For per-torrent controls,
tracker details and progress, use the Rustatio interface.

See [Architecture](docs/ARCHITECTURE.md) for the API and entity model and
[Contributing](CONTRIBUTING.md) for the CI and test setup.

## Project relationship

This repository contains only the Home Assistant integration.

Rustatio itself is developed independently by
[takitsu21](https://github.com/takitsu21/rustatio).

The integration is maintained by **r-jean-pierre**.

## License

The Home Assistant integration is licensed under the MIT License.

The bundled Rustatio brand icon comes from the upstream Rustatio project and
retains its upstream MIT attribution. See [NOTICE.md](NOTICE.md).
