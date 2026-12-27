"""Coordinateur : interroge BotPanel périodiquement (notifications + état)."""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    BotpanelApi,
    BotpanelApiError,
    BotpanelAuthError,
    BotpanelForbiddenError,
    BotpanelRateLimitError,
)
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class BotpanelCoordinator(DataUpdateCoordinator):
    """Récupère la liste des notifications, l'état et les infos de la clé."""

    def __init__(self, hass: HomeAssistant, api: BotpanelApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.api = api

    async def _async_update_data(self) -> dict:
        try:
            tout = await self.api.tout()
        except BotpanelAuthError as err:
            # HA propose alors « Reconfigurer » : on ne demande que la nouvelle clé.
            raise ConfigEntryAuthFailed(str(err)) from err
        except BotpanelRateLimitError as err:
            # Pas d'erreur rouge : on garde les dernières valeurs et on réessaie.
            _LOGGER.debug("BotPanel : %s", err)
            if self.data is not None:
                return self.data
            raise UpdateFailed(str(err)) from err
        except BotpanelForbiddenError as err:
            raise UpdateFailed(str(err)) from err
        except BotpanelApiError as err:
            raise UpdateFailed(f"Erreur BotPanel : {err}") from err
        return {"notifications": tout.get("notifications") or [], "state": tout.get("state") or {},
                "cle": tout.get("cle") or {}}
