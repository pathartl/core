from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_NAME
from .pjlink_api import PowerStatus


def _mute_value_to_bool(value: int) -> bool:
    # Treat any “mute on” value as shutter closed (video muted).
    # Common off values: 10, 20, 30. On values: 11, 21, 31 (and some devices use 32/33).
    return value not in (10, 20, 30)


class PJLinkPowerSwitch(CoordinatorEntity, SwitchEntity):
    def __init__(self, entry_id: str, coordinator, api, name: str) -> None:
        super().__init__(coordinator)
        self._api = api
        self._attr_name = f"{name} Power"
        self._attr_unique_id = f"{entry_id}_power"
        self._attr_icon = "mdi:projector"

    @property
    def is_on(self) -> bool | None:
        power = self.coordinator.data.get("power")
        if power is None:
            return None
        return power == PowerStatus.PoweredOn

    async def async_turn_on(self, **kwargs) -> None:
        await self._api.power_on()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self._api.power_off()
        await self.coordinator.async_request_refresh()


class PJLinkLensShutterSwitch(CoordinatorEntity, SwitchEntity):
    """
    “Lens shutter” is implemented as PJLink AV mute.
    If AVMT ? is unavailable (ERR3), we keep an optimistic last-known state.
    """
    def __init__(self, entry_id: str, coordinator, api, name: str) -> None:
        super().__init__(coordinator)
        self._api = api
        self._attr_name = f"{name} Lens Shutter"
        self._attr_unique_id = f"{entry_id}_lens_shutter"
        self._attr_icon = "mdi:blinds"
        self._last_known: bool | None = None

    @property
    def is_on(self) -> bool | None:
        mute = self.coordinator.data.get("mute")
        if mute is None:
            return self._last_known
        try:
            return _mute_value_to_bool(int(mute))
        except Exception:
            return self._last_known

    async def async_turn_on(self, **kwargs) -> None:
        # ON = shutter closed = mute on
        await self._api.mute_set(31)
        self._last_known = True
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        # OFF = shutter open = mute off
        await self._api.mute_set(30)
        self._last_known = False
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    api = data["api"]

    base_name = entry.data.get(CONF_NAME, "Projector")

    async_add_entities(
        [
            PJLinkPowerSwitch(entry.entry_id, coordinator, api, base_name),
            PJLinkLensShutterSwitch(entry.entry_id, coordinator, api, base_name),
        ]
    )
