"""Écran de configuration (UI) du composant BotPanel : URL + clé de l'appareil."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BotpanelApi, BotpanelApiError, BotpanelAuthError, BotpanelForbiddenError
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN


async def verifier(hass, base_url: str, api_key: str) -> tuple[dict | None, str | None]:
    """Teste la clé sur /api/integration/ping. Renvoie (réponse, code d'erreur)."""
    api = BotpanelApi(async_get_clientsession(hass), base_url, api_key)
    try:
        return await api.ping(), None
    except BotpanelAuthError:
        return None, "invalid_auth"
    except BotpanelForbiddenError:
        return None, "forbidden"
    except BotpanelApiError:
        return None, "cannot_connect"


class BotpanelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Ajout, nouvelle clé (reauth) et changement d'adresse (reconfigure)."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            _, erreur = await verifier(self.hass, user_input[CONF_BASE_URL], user_input[CONF_API_KEY])
            if erreur:
                errors["base"] = erreur
            else:
                await self.async_set_unique_id("botpanel")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="BotPanel", data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_BASE_URL, default="http://192.168.1.x:8080"): str,
                vol.Required(CONF_API_KEY): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    # --- Clé refusée (401) : on ne redemande que la clé --------------------
    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            _, erreur = await verifier(self.hass, entry.data[CONF_BASE_URL], user_input[CONF_API_KEY])
            if erreur:
                errors["base"] = erreur
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
        )

    # --- Changer l'adresse ou la clé sans tout supprimer ---------------------
    async def async_step_reconfigure(self, user_input=None):
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            _, erreur = await verifier(self.hass, user_input[CONF_BASE_URL], user_input[CONF_API_KEY])
            if erreur:
                errors["base"] = erreur
            else:
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_BASE_URL, default=entry.data.get(CONF_BASE_URL, "")): str,
                vol.Required(CONF_API_KEY): str,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)
