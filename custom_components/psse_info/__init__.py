# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

"""Komunikaty lokalnych stacji sanitarno-epidemiologicznych."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_ALIASES, CONF_DAYS, CONF_LOCALITY, CONF_MATERIALS, CONF_SOURCE
from .psse_info import get_notices

_LOGGER = logging.getLogger(__name__)
_PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    config = entry.data

    async def async_update():
        try:
            return await hass.async_add_executor_job(
                get_notices,
                config[CONF_LOCALITY],
                config[CONF_ALIASES],
                config[CONF_SOURCE],
                config[CONF_MATERIALS],
                config[CONF_DAYS],
                dt_util.now().date(),
            )
        except ValueError as error:
            raise UpdateFailed(str(error)) from error

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        config_entry=entry,
        name=entry.title,
        update_interval=timedelta(hours=1),
        update_method=async_update,
        always_update=False,
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, _PLATFORMS)
