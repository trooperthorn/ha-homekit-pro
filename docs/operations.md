# Operations

## Installing the test requirements

The suite tests entity logic through its own stub (`tests/conftest.py`), not
through a Home Assistant test harness, so `test.yml` installs only
`requirements_test.txt` and the aiohomekit fork. Locally, install the fork
in editable mode instead:

```bash
pip install -r requirements_test.txt
pip install -e ../aiohomekit-fork
```

Do not install `pytest-homeassistant-custom-component`. Its last release,
0.13.375 of 2026-10-25, pins `homeassistant==2026.10.4`, and core's own
harness README says not to install it together with `pytest-homeassistant`,
because the two supply overlapping fixtures. When `hass`-based tests are added, the harness is
`pytest-homeassistant`, which core publishes from
`packages/pytest-homeassistant` with the core version number, pinned to the
same version as `homeassistant` (`pytest-homeassistant==2026.12.0`).

## Bluetooth, USB, and Thread test dependencies

`sensor.py` and `connection.py` import directly from
`homeassistant.components.bluetooth` and `homeassistant.components.thread`
at module load time (the manifest declares `bluetooth` support and
`after_dependencies: ["thread"]`). Home Assistant only installs a
component's own requirements when that component is actually set up at
runtime; a static top-level import does not trigger that, and importing
`homeassistant.components.bluetooth` pulls in a chain through
`homeassistant.components.usb` and `homeassistant.components.hassio` as
well. `requirements_test.txt` lists every package in that chain
(`aiousbwatcher`, `serialx`, `bleak` and its related packages, `dbus-fast`,
`habluetooth`, `aiohasupervisor`, `python-otbr-api`, `pyroute2`) pinned to
the exact version core 2026.9.0's own manifests declare for `bluetooth`,
`usb`, `hassio`, and `thread`, so importing the integration's modules
succeeds without installing anything beyond what those specific chains
need.

## Running tests on Windows

The current suite tests entity logic directly against real captured HAP
data through a lightweight stub (`tests/conftest.py`) rather than through
the `hass` fixture, so it needs no harness plugin. `pytest.ini` still passes
`-p no:homeassistant`, which disabled the auto-loaded plugin of
`pytest-homeassistant-custom-component` when that package was installed;
nothing installed now registers that name.

`pytest-homeassistant` registers its pytest11 entry point as
`pytest_homeassistant` and loads `pytest_homeassistant.plugins` at startup,
which imports `homeassistant.runner`, which imports the Unix-only `fcntl`
module. Once it is installed for `hass`-based tests, run the suite under
WSL, Linux, or CI rather than native Windows.

## The respx pytest plugin is disabled

Since core 2026.12, `homeassistant/__init__.py` calls `httpx2.alias_httpx()`,
which raises `RuntimeError` if `httpx` was imported first. The test harness
installs `respx`, whose pytest plugin imports `httpx` while pytest loads its
plugins, before any test module can import `homeassistant`, so collection
fails. `pytest.ini` passes `-p no:respx`, the same option core sets in its own
`pyproject.toml`. Nothing in this suite uses respx. The option has no effect
where respx is not installed, as in CI, which installs only
`requirements_test.txt`.
