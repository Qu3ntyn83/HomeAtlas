"""Einrichtung über die Oberfläche: Adresse und API-Schlüssel."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_TOKEN, CONF_URL, DOMAIN
from .coordinator import HomeAtlasAuthError, HomeAtlasConnectError, fetch_summary

SCHEMA = vol.Schema({vol.Required(CONF_URL, default="http://homeatlas:8099"): str, vol.Required(CONF_TOKEN): str})


class HomeAtlasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Fragt Adresse und Schlüssel ab und prüft beide gegen /api/summary."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            token = user_input[CONF_TOKEN].strip()
            if not url.lower().startswith(("http://", "https://")):
                errors["base"] = "invalid_url"
            else:
                try:
                    await fetch_summary(self.hass, url, token)
                except HomeAtlasAuthError:
                    errors["base"] = "invalid_auth"
                except HomeAtlasConnectError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(url.lower())
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title="HomeAtlas", data={CONF_URL: url, CONF_TOKEN: token})
        return self.async_show_form(step_id="user", data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or {}), errors=errors)
