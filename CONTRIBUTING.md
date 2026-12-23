# Contributing

Contributions are welcome when they keep the integration focused and small.

## Development principles

- Prefer structured Rustatio API data over log parsing.
- Prefer aggregate Home Assistant entities over per-torrent entities.
- Avoid adding external runtime Python dependencies unless there is a clear
  benefit.
- Keep one shared coordinator refresh for all entities of a server.
- Preserve clear user-facing torrent terminology even when Rustatio internally
  uses the word `instance`.
- Add or update tests when behavior changes.

## Test environment

The reproducible test environment is defined in:

```text
requirements_test.txt
```

The pinned official `pytest-homeassistant[bluetooth]` release targets Home
Assistant 2026.12.3. The Bluetooth extra supplies the matching dependencies
required by the harness's automatic fixtures.

For local development on Linux with Python 3.14, install the pinned dependencies
and run the suite with coverage:

```bash
python -m pip install -r requirements_test.txt
python -m pytest --cov=custom_components.rustatio --cov-report=term-missing --cov-fail-under=90 -vv
```

## What the tests cover

The suite verifies:

- API response shapes, bearer authentication, timeouts and error mapping.
- Manual setup and Supervisor confirmation, including discovery updates,
  duplicate protection, reconfiguration and reauthentication.
- The ten entities, aggregate values, translated attribute labels, units and
  availability when polling fails and recovers.
- Device registry identity, standalone and Supervisor links, diagnostics
  privacy and config-entry unloading.

Tests should exercise Home Assistant through config entries and entity states
where practical. Small isolated HTTP-client behaviors may be tested directly.

## Continuous integration

| Check | Environment and scope |
| --- | --- |
| Tests | Home Assistant 2026.12.3, Python 3.14, pinned official harness, 90% minimum integration coverage |
| Minimum Home Assistant | Home Assistant 2026.1.0, Python 3.13, matching historical harness in a separate environment |
| Ruff | Pinned lint check for `custom_components/rustatio` and `tests`, with Python 3.13 as the target |
| Hassfest and HACS | Integration and repository metadata checks |
| Future compatibility | Weekly or manually triggered run against the latest available official harness, non-blocking |

Use the [Validate workflow](.github/workflows/validate.yml) and the
[minimum-version workflow](.github/workflows/minimum-home-assistant.yml) as the
reference for exact dependencies and commands. Ruff rules live in
[`pyproject.toml`](pyproject.toml).

## Versioning

The integration uses Semantic Versioning.

The version is stored in:

```text
custom_components/rustatio/manifest.json
```

A GitHub release should use a matching tag such as:

```text
v1.0.0
```
