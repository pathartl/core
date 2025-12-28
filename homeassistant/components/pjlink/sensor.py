# custom_components/pjlink/sensor.py
from __future__ import annotations

import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_NAME

_LOGGER = logging.getLogger(__name__)


class PJLinkBaseSensor(CoordinatorEntity, SensorEntity):
    def __init__(self, coordinator, name: str, unique_id: str) -> None:
        super().__init__(coordinator)
        self._attr_name = name
        self._attr_unique_id = unique_id


class PJLinkLampHoursSensor(PJLinkBaseSensor):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        lamp = self.coordinator.data.get("lamp")
        return getattr(lamp, "hours", None) if lamp else None


class PJLinkLampStateSensor(PJLinkBaseSensor):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        lamp = self.coordinator.data.get("lamp")
        if not lamp:
            return None
        return "on" if lamp.is_on else "off"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    _LOGGER.debug("Setting up PJLink sensors for entry_id=%s", entry.entry_id)

    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]

    base_name = entry.data.get(CONF_NAME, "Projector")

    entities = [
        PJLinkLampHoursSensor(coordinator, f"{base_name} Lamp Hours", f"{entry.entry_id}_lamp_hours"),
        PJLinkLampStateSensor(coordinator, f"{base_name} Lamp State", f"{entry.entry_id}_lamp_state"),
    ]

    async_add_entities(entities)
