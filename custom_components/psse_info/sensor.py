# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

"""Encje komunikatów odczytanych przez skrypt psse_info."""

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DAYS, CONF_LOCALITY, CONF_SOURCE


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PsseNoticesSensor(entry), PsseLatestNoticeSensor(entry)])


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


class PsseLatestNoticeSensor(CoordinatorEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE
    _attr_has_entity_name = True
    _attr_translation_key = "latest_notice"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_latest_notice"
        self._attr_translation_placeholders = {"entry_title": entry.title}

    @property
    def native_value(self) -> date | None:
        notices = self.coordinator.data
        return date.fromisoformat(notices[0]["data"]) if notices else None

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        notices = self.coordinator.data
        if not notices:
            return None
        latest_notice = notices[0]
        return {"title": latest_notice["tytul"], "url": latest_notice["url"]}
