"""Entity ID changes apply in place for every entity class.

Core removes and re-adds an entity of a custom integration on an entity_id
change when its class defines async_added_to_hass,
async_will_remove_from_hass or async_prepare_to_add_to_hass without also
defining async_entity_id_changed. See docs/decisions.md.
"""

import importlib
import pkgutil
from unittest.mock import patch

import pytest

from custom_components import homekit_controller_pro
from custom_components.homekit_controller_pro.entity import HomeKitEntity
from homeassistant.helpers import entity as entity_helper
from homeassistant.helpers.entity import Entity

# camera.py imports homeassistant.components.camera, which needs numpy, and
# requirements_test.txt does not install it. HomeKitCamera defines no
# lifecycle hook of its own.
UNIMPORTABLE_MODULES = {"camera"}


def _entity_classes() -> list[type[HomeKitEntity]]:
    """Import every platform and return HomeKitEntity and all its subclasses."""
    for module in pkgutil.iter_modules(homekit_controller_pro.__path__):
        if module.name not in UNIMPORTABLE_MODULES:
            importlib.import_module(f"{homekit_controller_pro.__name__}.{module.name}")
    found: set[type[HomeKitEntity]] = set()
    pending: list[type[HomeKitEntity]] = [HomeKitEntity]
    while pending:
        cls = pending.pop()
        if cls not in found:
            found.add(cls)
            pending.extend(cls.__subclasses__())
    return sorted(found, key=lambda cls: f"{cls.__module__}.{cls.__qualname__}")


def test_no_entity_class_is_readded_on_entity_id_change() -> None:
    requires_readd = getattr(entity_helper, "_entity_class_requires_readd", None)
    if requires_readd is None:
        pytest.skip("core no longer removes and re-adds on an entity_id change")

    classes = _entity_classes()

    assert len(classes) > 40
    assert [cls.__qualname__ for cls in classes if requires_readd(cls)] == []


def test_entity_id_changed_hooks_call_super() -> None:
    hook_owners = [
        cls for cls in _entity_classes() if "async_entity_id_changed" in vars(cls)
    ]
    assert {cls.__qualname__ for cls in hook_owners} >= {
        "HomeKitEntity",
        "HomeKitEventEntity",
    }

    for cls in hook_owners:
        entity = cls.__new__(cls)
        with patch.object(Entity, "async_entity_id_changed") as base_hook:
            entity.async_entity_id_changed("sensor.old_id")
        base_hook.assert_called_once_with("sensor.old_id")
