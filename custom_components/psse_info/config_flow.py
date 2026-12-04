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


def _form_schema(values):
    return vol.Schema({
        vol.Required(CONF_LOCALITY, default=values.get(CONF_LOCALITY, DEFAULT_LOCALITY)): str,
        vol.Required(CONF_SOURCE, default=values.get(CONF_SOURCE, DEFAULT_SOURCE)): str,
        vol.Optional(CONF_ALIASES, default=values.get(CONF_ALIASES, DEFAULT_ALIASES)): str,
        vol.Required(CONF_DAYS, default=values.get(CONF_DAYS, DEFAULT_DAYS)): vol.All(
            vol.Coerce(int), vol.Range(min=1)
        ),
        vol.Optional(CONF_MATERIALS, default=values.get(CONF_MATERIALS, "")): str,
        vol.Required(
            CONF_REFRESH_HOURS,
            default=values.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS),
        ): vol.All(int, vol.Range(min=1)),
    })


def _parse_form(values):
    source = values[CONF_SOURCE].strip()
    locality = values[CONF_LOCALITY].strip()
    materials = values.get(CONF_MATERIALS, "").strip()
    errors = {}
    if not normalize(locality):
        errors[CONF_LOCALITY] = "invalid_locality"
    for field, url in ((CONF_SOURCE, source), (CONF_MATERIALS, materials)):
        if field == CONF_MATERIALS and not url:
            continue
        try:
            cv.url(url)
        except vol.Invalid:
            errors[field] = "invalid_url"

    return {
        CONF_LOCALITY: locality,
        CONF_SOURCE: source,
        CONF_ALIASES: [
            alias.strip() for alias in values.get(CONF_ALIASES, "").split(",") if alias.strip()
        ],
        CONF_DAYS: values[CONF_DAYS],
        CONF_MATERIALS: [materials] if materials else [],
    }, errors


def _entry_identity(data):
    return f"{data[CONF_SOURCE].rstrip('/')}|{normalize(data[CONF_LOCALITY])}"


async def _async_check_source(hass, source):
    try:
        await hass.async_add_executor_job(next, listing(source), None)
    except ValueError as error:
        _LOGGER.debug("Could not read the PSSE listing: %s", error)
        return {CONF_SOURCE: "cannot_read_source"}
    return {}


class PsseOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            values = user_input
            data, errors = _parse_form(values)
            if not errors and data[CONF_SOURCE] != entry.data[CONF_SOURCE]:
                errors = await _async_check_source(self.hass, data[CONF_SOURCE])
            if not errors:
                unique_id = _entry_identity(data)
                existing = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id)
                if existing is not None and existing.entry_id != entry.entry_id:
                    errors["base"] = "already_configured"
                else:
                    options = {**entry.options, CONF_REFRESH_HOURS: values[CONF_REFRESH_HOURS]}
                    # Save the source and interval together so the listener reloads only once.
                    self.hass.config_entries.async_update_entry(
                        entry,
                        title=f"PSSE {data[CONF_LOCALITY]}",
                        unique_id=unique_id,
                        data={**entry.data, **data},
                        options=options,
                    )
                    return self.async_create_entry(title="", data=options)
        else:
            values = {
                **entry.data,
                CONF_ALIASES: ", ".join(entry.data[CONF_ALIASES]),
                CONF_MATERIALS: next(iter(entry.data[CONF_MATERIALS]), ""),
                CONF_REFRESH_HOURS: entry.options.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS),
            }

        return self.async_show_form(step_id="init", data_schema=_form_schema(values), errors=errors)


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
            data, errors = _parse_form(values)
            if not errors:
                errors = await _async_check_source(self.hass, data[CONF_SOURCE])
            if not errors:
                await self.async_set_unique_id(_entry_identity(data))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"PSSE {data[CONF_LOCALITY]}",
                    data=data,
                    options={CONF_REFRESH_HOURS: values[CONF_REFRESH_HOURS]},
                )

        return self.async_show_form(step_id="user", data_schema=_form_schema(values), errors=errors)
