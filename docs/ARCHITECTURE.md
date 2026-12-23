# Architecture

## Scope

This integration exposes aggregate Rustatio statistics to Home Assistant.

## Runtime layout

```text
Home Assistant Core
        |
        | HTTP every 30 s
        v
Rustatio server
        |
        +-- GET /api/instances/summary
        |
        +-- GET /api/watch/status
```

Each config entry represents one server and owns a `RustatioCoordinator`.
All entities for that server consume the same snapshot. The coordinator uses
Home Assistant's shared HTTP session.

## Source files

```text
custom_components/rustatio/
├── __init__.py          Config entry setup/unload
├── api.py               Minimal asynchronous Rustatio HTTP client
├── binary_sensor.py     Connectivity diagnostic
├── config_flow.py       Manual setup, Supervisor discovery and credential flows
├── const.py             Domain and defaults
├── coordinator.py       Polling and aggregation
├── diagnostics.py       Allowlisted diagnostics
├── entity.py            Shared device metadata
├── sensor.py            Aggregate sensors
├── url.py               Base URL validation
├── icons.json           Home Assistant entity icons
├── manifest.json        Integration metadata
├── UPSTREAM_LICENSE.txt Upstream asset license
├── brand/
│   ├── icon.png
│   └── icon@2x.png
└── translations/
    ├── en.json
    └── fr.json
```

## Rustatio terminology

Rustatio calls a managed torrent an `instance`.

The low-level API client keeps the upstream endpoint naming
(`/api/instances/summary`) because it mirrors Rustatio.

The coordinator translates the concept into Home Assistant-facing terminology:

```text
Rustatio instance        -> managed torrent
running instance         -> running torrent
watch file               -> torrent file in watch folder
tracker error instance   -> torrent with tracker error
```

This translation is kept at the coordinator/entity layer so the API code stays
easy to compare with the upstream API.

## Configuration and polling

Manual setup and Supervisor confirmation validate both API endpoints before
creating an entry. Supervisor discovery uses the discovery UUID to recognize a
previously discovered server when its address changes. Reconfiguration and
reauthentication update the existing entry in place.

Each coordinator refreshes both endpoints concurrently every 30 seconds while
entities are listening. Identical aggregate snapshots suppress listener
updates. Adding entities does not increase the request count.

## Aggregation

`/api/instances/summary` provides one compact record per managed Rustatio
torrent. The integration computes only straightforward global aggregations:

- number of records;
- number whose state is `running`;
- state/source counters;
- sum of torrent sizes;
- sum of cumulative uploaded/downloaded counters;
- sum of current upload/download rates;
- number with a nonblank tracker error or an invalid tracker flag.

Missing or blank state and source labels use `unknown`. Invalid or non-finite
numeric values contribute zero. A missing watch directory is shown as empty.

`/api/watch/status` directly supplies:

- watch service enabled state;
- watch directory;
- auto-start state;
- file count;
- loaded file count.

## Availability

Normal sensors inherit coordinator availability: if the API refresh fails,
Home Assistant marks them unavailable.

The `Connected` diagnostic binary sensor deliberately remains available so it
can represent the coordinator's last-update status as connected/disconnected.

## Authentication

The API client sends:

```text
Authorization: Bearer <token>
```

only when a token is configured.

HTTP 401 and 403 map to an authentication failure. During polling this triggers
Home Assistant's config-entry reauthentication mechanism. Other API failures
use fixed error messages to keep raw server responses out of logs.

## Units

Cumulative sizes are retained in bytes as native Home Assistant values.

Home Assistant receives only display suggestions (TB/GB) and is responsible for
the conversion.

Rustatio rates are expressed in KB/s by the upstream API/configuration model and
are represented as Home Assistant `kB/s` data-rate sensors.

## Entity model

Each server has one `DeviceEntryType.SERVICE` device, nine aggregate sensors and
one connectivity binary sensor. Registry identifiers are based on the config
entry and remain stable across reconfiguration. Entity and attribute labels
use the English and French translations. State attributes retain their
technical keys.

The device gets a **Visit** link for validated standalone URLs. For Supervisor
entries, the integration clears any stored link at setup and uses the internal
URL for polling. Users open the App from its own page through Ingress.

## Diagnostics

The Rustatio diagnostic payload contains an explicit list of aggregate counts
and status flags. It excludes entry data, API messages, paths and free-form
labels. If polling fails, the Rustatio section reports status without returning
the previous snapshot.

## Deliberate exclusions

The component does not expose:

- individual torrent entities;
- individual tracker names/errors as entities;
- seeder/leecher totals;
- ETA;
- stop-condition progress;
- seed-time progress;
- parsed log information;
- control buttons/services.

These exclusions keep the code small and avoid making Home Assistant depend on
less stable or highly granular Rustatio behavior.


See [Contributing](../CONTRIBUTING.md) for the automated test scope and CI jobs.
