"""Wrapper autour de l'API REST de Home Assistant.

Utilise httpx en mode asynchrone avec un client unique partage par l'app.
Le token longue duree provient de la config.
"""

from __future__ import annotations

import datetime as dt
import logging
import time
from typing import Any, Optional
from urllib.parse import quote

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class HomeAssistantError(Exception):
    """Erreur generique remontee par le client HA. `statut` : code HTTP, 0 sans reponse."""

    def __init__(self, message: str = "", statut: int = 0) -> None:
        super().__init__(message)
        self.statut = statut


class HomeAssistantClient:
    """Client HTTP pour l'API HA.

    Instancie un httpx.AsyncClient reutilisable. A fermer via `close()`
    (ou via le context manager) en fin de vie de l'application.
    """

    def __init__(self, base_url: str, token: str, timeout: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
        # Petit cache memoire pour les lectures lourdes ou tres frequentes :
        # l'autocompletion (Discord et site) relisait toutes les entites a chaque
        # lettre tapee, et l'apercu de l'editeur faisait un ping a chaque frappe.
        self._cache: dict[str, tuple[float, Any]] = {}

    def _cache_get(self, key: str) -> Any:
        hit = self._cache.get(key)
        if hit is not None and hit[0] > time.monotonic():
            return hit[1]
        return None

    def _cache_set(self, key: str, value: Any, ttl: float) -> Any:
        self._cache[key] = (time.monotonic() + ttl, value)
        return value

    # ---------- cycle de vie ----------
    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "HomeAssistantClient":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    # ---------- helpers internes ----------
    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = path if path.startswith("/") else f"/{path}"
        try:
            response = await self._client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            logger.error("Erreur HTTP HA (%s %s) : %s", method, url, exc)
            raise HomeAssistantError(str(exc)) from exc

        if response.status_code >= 400:
            logger.error(
                "Reponse HA %s sur %s %s : %s",
                response.status_code, method, url, response.text,
            )
            raise HomeAssistantError(
                f"HA {response.status_code}: {response.text[:200]}", response.status_code
            )

        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    # ---------- endpoints haut niveau ----------
    async def ping(self) -> bool:
        """Verifie que l'API HA repond."""
        return not await self.probleme()

    async def probleme(self) -> str:
        """Ce qui ne va pas avec Home Assistant, en francais simple ; vide s'il repond
        (GET /api/). Resultat garde 10 s."""
        cached = self._cache_get("probleme")
        if cached is not None:
            return cached
        texte = ""
        try:
            await self._request("GET", "/api/")
        except HomeAssistantError as exc:
            if exc.statut in (401, 403):
                texte = "Il refuse la clé de BotPanel (jeton d'accès à refaire)."
            elif exc.statut:
                texte = f"Il répond avec une erreur ({exc.statut})."
            elif isinstance(exc.__cause__, httpx.TimeoutException):
                texte = "Il ne répond pas (délai dépassé)."
            else:
                texte = "Il est injoignable."
        return self._cache_set("probleme", texte, 10)

    async def get_states(self) -> list[dict[str, Any]]:
        """Retourne l'etat de toutes les entites."""
        result = await self._request("GET", "/api/states")
        return result or []

    async def get_state(self, entity_id: str) -> Optional[dict[str, Any]]:
        """Retourne l'etat d'une entite ou None si absente."""
        try:
            return await self._request("GET", f"/api/states/{entity_id}")
        except HomeAssistantError:
            return None

    async def get_history(self, entity_ids: list[str], debut: dt.datetime) -> dict[str, list[dict[str, Any]]]:
        """Le passe de quelques entites, de `debut` a maintenant : {entity_id: [{state, last_changed}, ...]}.

        Sans `end_time`, HA s'arrete un jour apres le debut. Seul le premier point de chaque
        entite porte son `entity_id` (`minimal_response`).
        """
        def utc(d: dt.datetime) -> str:
            return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds")

        listes = await self._request(
            "GET", f"/api/history/period/{quote(utc(debut))}",
            params={"filter_entity_id": ",".join(entity_ids), "end_time": utc(dt.datetime.now(dt.timezone.utc)),
                    "minimal_response": "", "no_attributes": ""},
            timeout=30.0,
        )
        return {points[0]["entity_id"]: points for points in listes or [] if points}

    async def get_services(self) -> list[dict[str, Any]]:
        """Retourne la liste des domaines/services disponibles (gardee 5 min)."""
        cached = self._cache_get("services")
        if cached is not None:
            return cached
        result = await self._request("GET", "/api/services")
        return self._cache_set("services", result or [], 300)

    async def call_service(
        self,
        domain: str,
        service: str,
        data: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Declenche un service HA (ex: light.turn_on).

        Args:
            domain: domaine du service (ex: "light", "script").
            service: nom du service (ex: "turn_on", "toggle").
            data: payload additionnel (ex: {"entity_id": "light.salon"}).
        """
        payload = data or {}
        logger.info("HA call_service %s.%s payload=%s", domain, service, payload)
        return await self._request(
            "POST",
            f"/api/services/{domain}/{service}",
            json=payload,
        )

    async def render_template(self, template: str) -> str:
        """Demande a HA de rendre un template Jinja.

        POST /api/template -> renvoie la string rendue.
        Permet d'utiliser la syntaxe officielle HA dans les notifications :
            {{ states('sensor.x') }}
            {{ state_attr('sensor.x', 'attr') }}
            {% if ... %}...{% endif %}
        """
        try:
            result = await self._request(
                "POST",
                "/api/template",
                json={"template": template},
            )
        except HomeAssistantError as exc:
            logger.warning("Template HA non rendu (%s) : %s", template[:60], exc)
            raise
        # HA renvoie un texte brut (parfois dans un .text si non-JSON)
        return result if isinstance(result, str) else str(result)

    # ---------- helpers pour l'autocompletion du site ----------
    async def list_entity_ids(
        self, domain_filter: Optional[str] = None
    ) -> list[dict[str, str]]:
        """Retourne [{entity_id, friendly_name}] pour l'autocompletion.

        Args:
            domain_filter: si fourni, ne garde que les entites de ce domaine
                (ex: "light" pour ne renvoyer que les lumieres).
        """
        # Liste gardee 30 s : l'autocompletion appelle ceci a chaque lettre tapee.
        cached = self._cache_get("entities")
        if cached is None:
            cached = self._cache_set("entities", await self.get_states(), 30)
        states = cached
        result: list[dict[str, str]] = []
        for state in states:
            entity_id: str = state.get("entity_id", "")
            if not entity_id:
                continue
            if domain_filter and not entity_id.startswith(f"{domain_filter}."):
                continue
            attrs = state.get("attributes", {})
            friendly = attrs.get("friendly_name") or entity_id
            result.append(
                {
                    "entity_id": entity_id,
                    "friendly_name": friendly,
                    "domain": entity_id.split(".", 1)[0],
                    "state": str(state.get("state", "")),
                    "unit": str(attrs.get("unit_of_measurement") or ""),
                }
            )
        result.sort(key=lambda e: e["friendly_name"].lower())
        return result

    async def list_services_flat(self) -> list[dict[str, str]]:
        """Applatit la liste des services en [{service, description}].

        Ex: ("light.turn_on", "Turn on a light").
        """
        services_domains = await self.get_services()
        flat: list[dict[str, str]] = []
        for domain_obj in services_domains:
            domain = domain_obj.get("domain", "")
            services = domain_obj.get("services", {})
            for service_name, service_data in services.items():
                full = f"{domain}.{service_name}"
                desc = (
                    service_data.get("description")
                    or service_data.get("name")
                    or full
                )
                flat.append({"service": full, "description": desc})
        flat.sort(key=lambda s: s["service"])
        return flat


# Singleton — instance partagee par le bot et l'API.
ha_client = HomeAssistantClient(
    base_url=settings.ha_base_url,
    token=settings.ha_token,
)
