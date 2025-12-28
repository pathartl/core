from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .pjlink_api import PJLinkApi, PJLinkException, PJLinkDeviceError

_LOGGER = logging.getLogger(__name__)


async def _optional(awaitable, *, label: str):
    try:
        return await awaitable
    except PJLinkDeviceError as err:
        if err.error_code == "ERR3":
            _LOGGER.warning("PJLink optional command unavailable (%s): %s", label, err, exc_info=True)
            return None
        raise


class PJLinkCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, api: PJLinkApi) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name="PJLink",
            update_interval=timedelta(seconds=30),
        )
        self.api = api

    async def _async_update_data(self) -> dict:
        try:
            power, input_src, mute, lamp, errors, name, mfg, product, other, inputs = await asyncio.gather(
                self.api.power_status(),
                _optional(self.api.input_get(), label="INPT ?"),
                _optional(self.api.mute_get(), label="AVMT ?"),
                _optional(self.api.lamp_get(), label="LAMP ?"),
                _optional(self.api.errors_get(), label="ERST ?"),
                _optional(self.api.name_get(), label="NAME ?"),
                _optional(self.api.manufacturer_get(), label="INF1 ?"),
                _optional(self.api.product_get(), label="INF2 ?"),
                _optional(self.api.other_info_get(), label="INFO ?"),
                _optional(self.api.inputs_list(), label="INST ?"),
            )

            return {
                "power": power,
                "input": input_src,
                "mute": mute,        # may be None
                "lamp": lamp,        # may be None
                "errors": errors,    # may be None
                "name": name,
                "manufacturer": mfg,
                "product": product,
                "other": other,
                "inputs": inputs,    # may be None (unsupported) or string depending on your api
            }
        except PJLinkException as err:
            raise UpdateFailed(str(err)) from err
