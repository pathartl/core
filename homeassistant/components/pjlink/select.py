from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_NAME


# Port of your GetInputDescription mapping (condensed).
INPUT_DESCRIPTIONS = {
    11: "RGB D-Sub",
    12: "RGB 5 BNC",
    13: "RGB DVI-I Analog",
    14: "RGB SCART",
    15: "RGB M1-DA",
    21: "Video Composite",
    22: "Video Component",
    23: "Video Component (BNC)",
    24: "Video S-Video",
    25: "Video D-Terminal",
    31: "Digital DVI-I Digital",
    32: "Digital DVI-D",
    33: "Digital HDMI",
    34: "Digital SDI",
    35: "Digital DisplayPort",
    36: "Digital Wireless HDMI",
    41: "Storage USB",
    42: "Storage PC Card",
    43: "Storage CompactFlash",
    44: "Storage SD Card",
    51: "Network Wired",
    52: "Network Wireless",
    53: "Network USB-B",
    54: "Network Wireless USB",
    55: "Network Bluetooth",
}


def _format_option(code: int) -> str:
    desc = INPUT_DESCRIPTIONS.get(code)
    return f"{code} - {desc}" if desc else str(code)


def _parse_option(option: str) -> int:
    # Options are "33 - Digital HDMI" -> take first token as int
    token = option.split("-", 1)[0].strip()
    return int(token)


def _parse_inst_value(inst) -> list[int] | None:
    """
    Coordinator may provide:
      - None (unsupported/unavailable)
      - raw string (e.g. "11 33 35")
      - list[int]
    """
    if inst is None:
        return None
    if isinstance(inst, list):
        return [int(x) for x in inst]
    if isinstance(inst, str):
        codes: list[int] = []
        for part in inst.split():
            if part.isdigit():
                codes.append(int(part))
        return codes
    return None


class PJLinkInputSelect(CoordinatorEntity, SelectEntity):
    def __init__(self, entry_id: str, coordinator, api, name: str) -> None:
        super().__init__(coordinator)
        self._api = api
        self._attr_name = f"{name} Input"
        self._attr_unique_id = f"{entry_id}_input"
        self._attr_icon = "mdi:video-input-hdmi"

    @property
    def options(self) -> list[str]:
        inst = _parse_inst_value(self.coordinator.data.get("inputs"))

        # If the device can list inputs, use that list.
        if inst:
            return [_format_option(x) for x in inst]

        # Otherwise provide a sane static list (common PJLink source codes).
        return [_format_option(x) for x in sorted(INPUT_DESCRIPTIONS.keys())]

    @property
    def current_option(self) -> str | None:
        src = self.coordinator.data.get("input")
        if src is None:
            return None
        try:
            return _format_option(int(src))
        except Exception:
            return None

    async def async_select_option(self, option: str) -> None:
        code = _parse_option(option)
        await self._api.input_set(code)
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

    async_add_entities([PJLinkInputSelect(entry.entry_id, coordinator, api, base_name)])
