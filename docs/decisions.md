# Decisions

## 2026-09-03: HACS "brands" check ignored

HACS validation fails the `brands` check unless a repository either ships
`custom_components/homekit_controller_pro/brand/icon.png` or is listed in
the home-assistant/brands repository. This repository is a personal fork
installed directly by URL, not a submission to the HACS default store or
to home-assistant/brands, and has no icon artwork to ship. `validate.yml`
ignores the `brands` check rather than fabricating a placeholder icon;
revisit if real brand artwork is ever produced.

## 2026-09-03: removed the space in the aiohomekit requirement URL

`manifest.json`'s `aiohomekit` requirement used the PEP 508 direct-URL form
`aiohomekit @ https://...`. hassfest hard-rejects any requirement string
containing a space, so this failed manifest validation the first time this
repository actually ran hassfest in CI. PEP 508's grammar does not require
whitespace around `@`; the requirement is now `aiohomekit@https://...`,
which `packaging.requirements.Requirement` parses identically.

## Undated: lowercase homekit_id storage workaround

An earlier version of this integration stored a pairing's `homekit_id` in
the entity-map storage cache in lowercase for some pairings. `async_delete_map`
checks both the stored ID and its lowercased form when deleting a cache
entry, so a cache entry written under the old lowercase behavior is still
found and removed. The workaround stays until the storage format is
verified clean of lowercase-keyed entries across all installs, which cannot
be confirmed from this repository alone.

## 2026-09-22: STATUS_ACTIVE surfaced, STATUS_LO_BATT suppression rule changed

The Rear Bedroom ecobee remote sensor failed on 2026-08-20 and reported it
three independent ways -- `STATUS_ACTIVE` false on all three of its copies,
`STATUS_LO_BATT` set on all four of its copies, and `Current Temperature`
pinned at its declared `maxValue` sentinel (100.0 C) -- while the
integration surfaced only `BATTERY_LEVEL=100`, the one value that was
actually wrong (see docs/device-notes.md). Two changes:

- `STATUS_ACTIVE` is now surfaced as a diagnostic binary sensor
  (`BinarySensorDeviceClass.CONNECTIVITY`, `True` means the sensor is
  actively reporting valid data; see
  `homeassistant/components/binary_sensor/__init__.py` line 47 in the core
  2026.9.1 reference clone: "On means connected, Off means disconnected").
  Registered in both `binary_sensor.CHARACTERISTIC_BINARY_SENSORS` and
  `const.CHARACTERISTIC_PLATFORMS`; each remote sensor exposes three copies
  (Motion/Occupancy/Temperature services) and only one becomes an entity.
  A name- or service-label-based duplicate key (the approach already used
  for low battery dedup elsewhere in this file's history) does not work
  here: each service's own `NAME` characteristic differs from the others
  (e.g. "Rear Bedroom Motion" vs "Rear Bedroom Occupancy" vs "Rear Bedroom
  Temperature"), so a same-key comparison never matches and all three
  copies would become separate entities. `_is_earliest_service_for_characteristic`
  instead picks whichever service has the lowest `iid`, unconditionally, with
  no name-based scoping (kept as a separate function from the low battery
  dedup helper for that reason, rather than sharing one).
- `STATUS_LO_BATT` no longer suppresses every copy just because the
  accessory has a `BATTERY_SERVICE`. The old rule
  (`_should_skip_low_battery_characteristic`) rejected the battery
  service's own copy outright and then rejected the rest whenever any
  `BATTERY_SERVICE` existed at all, producing zero low battery entities on
  any accessory whose battery service also reports `BATTERY_LEVEL` (every
  ecobee SmartSensor). The new rule (`_is_chosen_low_battery_characteristic`)
  creates exactly one low battery entity per accessory: the battery
  service's own copy when the battery service exposes `STATUS_LO_BATT`,
  otherwise the earliest remaining copy by service iid. This is additive
  for existing users: it only creates entities where none existed, no
  entity that previously existed disappears or changes ID.
- `HomeKitBatterySensor.extra_state_attributes` now includes `low_battery`
  (bool, from the existing `is_low_battery` property) as a belt-and-braces
  measure, so the contradiction is visible even on an accessory where no
  low battery binary sensor entity ends up being created for some other
  reason.
- Range/clamp validation on `Current Temperature` was explicitly considered
  and rejected: 100.0 C sits exactly at the characteristic's own declared
  `maxValue`, so a clamp or range check would treat it as a valid boundary
  value and would not have caught this. `STATUS_ACTIVE` is the correct
  detector for "this reading is not real data," not a value-range check.

### Tests must drive the dispatch path, not just the entity classes

The first version of these tests constructed `CharacteristicBinarySensor`
and `HomeKitBatterySensor` objects directly and asserted on `is_on` and
`native_value`. Those assertions are worth keeping, but on their own they
would have passed before the fix as well: the entity classes were never
broken, they were simply never instantiated, because
`async_add_characteristic` returned `False`.

`tests/conftest.py` therefore grew `dispatch_platform`, which runs a
platform's real `async_setup_entry`, captures the service listeners and
characteristic factories it registers, drives them over the whole entity
map, and returns the entities that were actually added. Entity counts from
that helper are what pin the regression: the low battery count was 0 before
this change and is 8 after.

The two dispatch tables are covered separately because they fail
differently. `CHARACTERISTIC_PLATFORMS` in `const.py` is consumed by
`connection.py` to decide which platform is offered a characteristic, so it
is not exercised by driving a single platform's factory; a direct assertion
covers it. `CHARACTERISTIC_BINARY_SENSORS` in the platform is covered by the
entity counts. Both mutations were verified to fail the suite before this
was committed. Registering a characteristic in one table only is the live
defect behind the missing ecobee `number` entities, so this pairing is the
guard against repeating it on a new characteristic.

## 2026-09-04: Two scanner findings judged not applicable

The `ha-dev-current` scanner flags `sensor.py`'s `self.default_name` under the
device-registry rule that retires `DeviceInfo(default_name=...)`. That
attribute is `HomeKitEntity.default_name`, the entity's own property built
from the characteristic name, and never reaches `DeviceInfo`. It also flags
the doorbell event entity under the 2027.4 `DoorbellEventType.RING` rule
because it keys on `EventDeviceClass.DOORBELL`; `DOORBELL_EVENT_VALUES`
already maps a single press to `DoorbellEventType.RING`, matching core's
`homekit_controller`. Neither site changes.


## 2026-09-22: unreachable media players may present as off

The two paired Roku accessories show every entity as `unavailable` whenever
the television is switched off. That is technically accurate, because a Roku
that is off leaves the network and stops answering HomeKit entirely, but it
reads to a user as a broken integration rather than a television someone
turned off.

HomeKit gives no way to distinguish the two. There is no "standby" or
"reachable but off" signal: the accessory is either answering or it is not.
So this cannot be fixed by reading the device more carefully, only by
choosing which of the two readings to present. That is a preference, not a
fact, so it is an option (`unreachable_media_player_as_off`, default off)
rather than a behaviour change.

When enabled, `HomeKitTelevision.available` returns True for an unreachable
accessory and `HomeKitTelevision.state` returns `MediaPlayerState.OFF`. The
default is unchanged.

The option is scoped to the media player platform and must stay that way.
Applying the same treatment to sensors would report a dead sensor as a
plausible looking value instead of as unavailable, which is precisely the
failure the STATUS_ACTIVE and low battery work exists to surface. The Rear
Bedroom SmartSensor spent over a month dead behind a healthy looking
reading. `test_option_does_not_apply_to_sensors` pins the boundary.

The separate, still open Roku issue recorded in docs/device-notes.md, that
availability may flip through either of two independent code paths in
connection.py, is not addressed here. This option changes presentation only.
It does not diagnose or change why an accessory is considered unavailable.

## 2026-12-03: Core 2026.12 device info migration; cover tilt properties not adopted

Core 2026.12 deprecates the device info constants in `homeassistant.const`
and dict-style use of `DeviceInfo`, both removed in 2027.12 (developer blog
posts of 2026-11-10 and 2026-11-19). `__init__.py` now reads
`device_info_for_accessory(accessory).identifiers` and no longer imports
`ATTR_IDENTIFIERS`. `connection.py` sets `device_info.via_device_id` as an
attribute and registers through
`device_registry.async_get_or_create_from_info`. Setting the attribute is
safe because `device_info_for_accessory` builds a new `DeviceInfo` on every
call, so nothing shared is modified.

Core 2026.12 also adds four optional cover properties,
`open_tilt_position`, `closed_tilt_positions`, `tilt_start_angle`, and
`tilt_end_angle` (post of 2026-11-25, `components/cover/entity.py`). No
property or attribute in `cover.py` uses one of those names, so there is no
clash. The properties are not set here: adopting them changes what
`toggle_tilt` and scenes do for existing users, and the integration does not
know which end of a given accessory's tilt range is the open one. A cover
that supports `SET_TILT_POSITION` therefore reports the core defaults,
`open_tilt_position` 100 and `closed_tilt_positions` `[0]`. The suite has no
cover state snapshots, so no test changed.

## 2026-12-07: Entity ID changes apply in place

Since core 2026.11 an `entity_id` change in the entity registry is applied
in place, but core still removes and re-adds an entity of a custom
integration whose class defines `async_added_to_hass`,
`async_will_remove_from_hass` or `async_prepare_to_add_to_hass` until that
class, or a subclass of it, implements `async_entity_id_changed`. Core
removes that fallback in 2027.11 (developer blog post of 2026-10-12, "New
entity lifecycle hooks"; `_entity_class_requires_readd` in core
`helpers/entity.py`). `HomeKitEntity` defines both add and remove hooks and
`HomeKitEventEntity` defines its own `async_added_to_hass`, and the opt-in
counts per class, so both implement the hook and call `super()`.

Nothing in either class is keyed on the `entity_id`. Characteristic
subscriptions, the event subscription and the connection's entity keys all
use `(aid, iid)`, and `climate.py` reads `self.entity_id` only when it logs.
The hooks therefore only opt in. The in-place path also stops
`async_will_remove_from_hass` from running on a rename. That hook discards
the entity's key from `HKDevice.entities` while the re-add put the same
object back, which, from reading `connection.py`, let a later
`add_entities` pass offer the same service to the platform again. That was
not exercised against a live instance.

`tests/test_entity_id_change.py` asks core's own check about every entity
class the suite can import; all 51 needed the re-add before this change.
`camera.py` is left out because its core platform needs numpy, which the
test requirements do not install, and `HomeKitCamera` defines no lifecycle
hook of its own.

Rejected: leaving the classes on the fallback until 2027.11, because the
re-add runs the remove hook described above on every rename.

## 2026-12-07: Marketplace metadata; brands ignore kept, license ignore dropped

The manifest declares the values core 2026.12.0 gives its own
`homekit_controller`. `categories` is `hubs_protocols`: the integration is a
HomeKit controller that brings in many kinds of accessories (thermostats,
sensors, irrigation, televisions, smoke alarms), and the categories page
puts a protocol that does that in Hubs & protocols. No subcategory covers
HomeKit, which runs over IP and Bluetooth. `connectivity` is `homekit`:
every accessory is reached over HomeKit Accessory Protocol, found through
the `_hap._tcp` and `_hap._udp` zeroconf matchers or the Apple Bluetooth
matcher. Core describes `homekit` as Apple's HomeKit protocol over Wi-Fi,
Thread or Bluetooth, and the connectivity page asks for the protocol, not
the radio, so neither `bluetooth` nor `network` is added. The integration
reaches no cloud service.

The HACS action keeps ignoring `brands`. There is still no icon artwork,
the domain is not in the brands repository (`domains.json` on
brands.home-assistant.io, read 2026-12-07), and custom integrations must
not use Home Assistant branded images (contributors docs,
`marketplace/guides/integrations.md`). The catalog does not accept ignored
checks, so the icon is a prerequisite for a catalog submission. It does not
block installs from the README link.

The `license` ignore on branches other than `main` is dropped. The docs
do not list `license` among the checks that may be skipped
(`marketplace/reference/validation.md`), and the pull request run of the
2026.12 sweep is the evidence that the check passes off `main` without it.
