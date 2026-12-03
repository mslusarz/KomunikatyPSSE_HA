# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

"""Encja komunikatów odczytanych przez skrypt psse_info."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DAYS, CONF_LOCALITY, CONF_SOURCE


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PsseNoticesSensor(entry)])


class PsseNoticesSensor(CoordinatorEntity, SensorEntity):
    _attr_icon = "mdi:newspaper-variant-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_name = entry.title
        self._attr_unique_id = entry.entry_id
        self._config = entry.data

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict:
        notices = self.coordinator.data
        latest = notices[0] if notices else {}
        return {
            "locality": self._config[CONF_LOCALITY],
            "source": self._config[CONF_SOURCE],
            "days": self._config[CONF_DAYS],
            "latest_date": latest.get("data"),
            "latest_title": latest.get("tytul"),
            "latest_url": latest.get("url"),
            "notices": notices,
        }
