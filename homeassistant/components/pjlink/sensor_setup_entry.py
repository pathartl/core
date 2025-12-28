from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, CONF_NAME
from .sensor import (
    PJLinkLampHoursSensor,
    PJLinkLampStateSensor,
    PJLinkErrorSensor,
    PJLinkInfoSensor,
)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base = entry.data[CONF_NAME]

    entities = [
        PJLinkLampHoursSensor(entry.entry_id, coordinator, f"{base} Lamp Hours", "lamp_hours"),
        PJLinkLampStateSensor(entry.entry_id, coordinator, f"{base} Lamp State", "lamp_state"),

        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Fan", "err_fan", "fan"),
        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Lamp", "err_lamp", "lamp"),
        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Temperature", "err_temp", "temperature"),
        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Cover", "err_cover", "cover_open"),
        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Filter", "err_filter", "filter"),
        PJLinkErrorSensor(entry.entry_id, coordinator, f"{base} Error Other", "err_other", "other"),

        PJLinkInfoSensor(entry.entry_id, coordinator, f"{base} Device Name", "info_name", "name"),
        PJLinkInfoSensor(entry.entry_id, coordinator, f"{base} Manufacturer", "info_mfg", "manufacturer"),
        PJLinkInfoSensor(entry.entry_id, coordinator, f"{base} Product", "info_product", "product"),
        PJLinkInfoSensor(entry.entry_id, coordinator, f"{base} Other Info", "info_other", "other"),
    ]

    async_add_entities(entities)
