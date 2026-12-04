# SPDX-License-Identifier: MIT
# Copyright 2026 Marcin Ślusarz <marcin.slusarz@gmail.com>

"""Konfiguracja źródła i miejscowości."""

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_ALIASES,
    CONF_DAYS,
    CONF_LOCALITY,
    CONF_MATERIALS,
    CONF_REFRESH_HOURS,
    CONF_SOURCE,
    DEFAULT_ALIASES,
    DEFAULT_DAYS,
    DEFAULT_LOCALITY,
    DEFAULT_REFRESH_HOURS,
    DEFAULT_SOURCE,
    DOMAIN,
)
from .psse_info import listing, normalize

_LOGGER = logging.getLogger(__name__)


class PsseOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="", data={**self.config_entry.options, **user_input}
            )

        schema = vol.Schema({
            vol.Required(
                CONF_REFRESH_HOURS,
                default=self.config_entry.options.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS),
            ): vol.All(int, vol.Range(min=1)),
        })
        return self.async_show_form(step_id="init", data_schema=schema)


class PsseConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PsseOptionsFlow:
        return PsseOptionsFlow()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        values = user_input or {}
        if user_input is not None:
            source = user_input[CONF_SOURCE].strip()
            locality = user_input[CONF_LOCALITY].strip()
            materials = user_input.get(CONF_MATERIALS, "").strip()
            if not normalize(locality):
                errors[CONF_LOCALITY] = "invalid_locality"
            for field, url in ((CONF_SOURCE, source), (CONF_MATERIALS, materials)):
                if field == CONF_MATERIALS and not url:
                    continue
                try:
                    cv.url(url)
                except vol.Invalid:
                    errors[field] = "invalid_url"

            if not errors:
                await self.async_set_unique_id(f"{source.rstrip('/')}|{normalize(locality)}")
                self._abort_if_unique_id_configured()
                try:
                    await self.hass.async_add_executor_job(next, listing(source), None)
                except ValueError as error:
                    _LOGGER.debug("Could not read the PSSE listing: %s", error)
                    errors[CONF_SOURCE] = "cannot_read_source"
                else:
                    return self.async_create_entry(
                        title=f"PSSE {locality}",
                        data={
                            CONF_LOCALITY: locality,
                            CONF_SOURCE: source,
                            CONF_ALIASES: [
                                alias.strip()
                                for alias in user_input.get(CONF_ALIASES, "").split(",")
                                if alias.strip()
                            ],
                            CONF_DAYS: user_input[CONF_DAYS],
                            CONF_MATERIALS: [materials] if materials else [],
                        },
                    )

        schema = vol.Schema({
            vol.Required(CONF_LOCALITY, default=values.get(CONF_LOCALITY, DEFAULT_LOCALITY)): str,
            vol.Required(CONF_SOURCE, default=values.get(CONF_SOURCE, DEFAULT_SOURCE)): str,
            vol.Optional(CONF_ALIASES, default=values.get(CONF_ALIASES, DEFAULT_ALIASES)): str,
            vol.Required(CONF_DAYS, default=values.get(CONF_DAYS, DEFAULT_DAYS)): vol.All(
                vol.Coerce(int), vol.Range(min=1)
            ),
            vol.Optional(CONF_MATERIALS, default=values.get(CONF_MATERIALS, "")): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
