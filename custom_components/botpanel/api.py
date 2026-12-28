"""Petit client HTTP vers l'API d'intégration BotPanel (/api/integration/*).

Chaque appareil a sa propre clé (BotPanel → Paramètres → Intégrations →
Appareils connectés). Elle part dans `Authorization: Bearer …` et, pour les
anciennes versions de BotPanel, dans `X-API-Key`.
"""
from __future__ import annotations

import asyncio

import aiohttp


class BotpanelApiError(Exception):
    """Erreur générique de communication avec BotPanel."""


class BotpanelAuthError(BotpanelApiError):
    """Clé manquante, fausse ou révoquée (HTTP 401)."""


class BotpanelForbiddenError(BotpanelApiError):
    """La clé est bonne mais n'a pas le droit demandé (HTTP 403)."""


class BotpanelRateLimitError(BotpanelApiError):
    """Trop d'appels pour cette clé (HTTP 429) : on réessaie au cycle suivant."""


class BotpanelAncienError(BotpanelApiError):
    """Ce BotPanel ne connaît pas encore /tout (avant la 2.10.0)."""


TOUT = "/api/integration/tout"
_DROITS = {
    "/api/integration/notifications": "notifications",
    "/api/integration/trigger": "integration",
    "/api/integration/state": "integration",
    "/api/integration/tout": "integration » et « notifications",
}


class BotpanelApi:
    """Accès aux routes machine de BotPanel, avec la clé de l'appareil."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str, api_key: str) -> None:
        self._session = session
        self._base = base_url.rstrip("/")
        self._key = api_key.strip()

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}", "X-API-Key": self._key}

    async def _appel(self, methode: str, path: str, payload: dict | None = None):
        try:
            async with asyncio.timeout(10):
                async with self._session.request(
                    methode, self._base + path, headers=self.headers, json=payload
                ) as resp:
                    if resp.status == 401:
                        raise BotpanelAuthError("Clé BotPanel refusée (fausse ou révoquée).")
                    if resp.status == 404 and path == TOUT:
                        raise BotpanelAncienError("BotPanel d'avant la 2.10.0.")
                    if resp.status == 403:
                        droit = _DROITS.get(path, "demandé")
                        raise BotpanelForbiddenError(
                            f"Cette clé n'a pas le droit « {droit} » "
                            "(BotPanel → Appareils connectés)."
                        )
                    if resp.status == 429:
                        raise BotpanelRateLimitError("Trop d'appels : nouvel essai au prochain cycle.")
                    resp.raise_for_status()
                    return await resp.json()
        except BotpanelApiError:
            raise
        except Exception as err:  # noqa: BLE001
            raise BotpanelApiError(str(err)) from err

    async def ping(self) -> dict:
        """Vérifie la clé ; renvoie aussi son nom et ses droits (`cle`)."""
        return await self._appel("GET", "/api/integration/ping")

    async def notifications(self) -> list[dict]:
        return await self._appel("GET", "/api/integration/notifications")

    async def state(self) -> dict:
        return await self._appel("GET", "/api/integration/state")

    async def tout(self) -> dict:
        """Clé, notifications et état en un seul appel ; en trois avec un ancien BotPanel."""
        try:
            return await self._appel("GET", TOUT)
        except BotpanelAncienError:
            ping = await self.ping()
            return {"cle": ping.get("cle"), "notifications": await self.notifications(), "state": await self.state()}

    async def trigger(self, notif_id: int | None = None, slug: str | None = None) -> dict:
        return await self._appel("POST", "/api/integration/trigger", {"id": notif_id, "slug": slug})
