"""Module Home Assistant (custom_components/botpanel) : clé, reauth, en-têtes.

Home Assistant n'est pas installé pour les tests : on pose de petits modules
de remplacement, juste ce qu'il faut pour importer le composant.
"""
from __future__ import annotations

import asyncio
import sys
import types

import pytest


def _module(nom: str, **attrs):
    mod = types.ModuleType(nom)
    mod.__dict__.update(attrs)
    sys.modules[nom] = mod
    return mod


def _poser_stubs() -> None:
    try:  # vrai Home Assistant présent : rien à faire
        import homeassistant  # noqa: F401
        return
    except ImportError:
        pass

    class _Schema:
        def __init__(self, schema=None, *a, **k):
            self.schema = schema

        def __call__(self, data):
            return data

    class _Cle(str):
        def __new__(cls, nom, default=None, **k):
            obj = str.__new__(cls, nom)
            obj.default = default
            return obj

    if "voluptuous" not in sys.modules:
        _module("voluptuous", Schema=_Schema, Required=_Cle, Optional=_Cle, Coerce=lambda t: t)

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            pass

        async def async_set_unique_id(self, uid):
            self.unique_id = uid

        def _abort_if_unique_id_configured(self):
            pass

        def async_create_entry(self, title, data):
            return {"type": "create_entry", "title": title, "data": data}

        def async_show_form(self, step_id, data_schema=None, errors=None):
            return {"type": "form", "step_id": step_id, "errors": errors or {}}

        def _get_reauth_entry(self):
            return self.entry

        def _get_reconfigure_entry(self):
            return self.entry

        def async_update_reload_and_abort(self, entry, data_updates=None):
            entry.data = {**entry.data, **(data_updates or {})}
            return {"type": "abort", "reason": "reauth_successful"}

    class ConfigEntryAuthFailed(Exception):
        pass

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, name=None, update_interval=None):
            self.hass = hass
            self.data = None

        def __class_getitem__(cls, item):
            return cls

    class CoordinatorEntity:
        def __init__(self, coordinator):
            self.coordinator = coordinator

        def __class_getitem__(cls, item):
            return cls

    ha = _module("homeassistant")
    ha.config_entries = _module("homeassistant.config_entries", ConfigFlow=ConfigFlow, ConfigEntry=object)
    _module("homeassistant.core", HomeAssistant=object, ServiceCall=object)
    _module("homeassistant.exceptions", ConfigEntryAuthFailed=ConfigEntryAuthFailed)
    _module("homeassistant.const", EntityCategory=types.SimpleNamespace(DIAGNOSTIC="diagnostic"))
    _module("homeassistant.helpers")
    _module("homeassistant.helpers.config_validation", entity_id=str, string=str)
    _module("homeassistant.helpers.entity_registry", async_get=lambda hass: None)
    _module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: hass.session)
    _module("homeassistant.helpers.update_coordinator",
            DataUpdateCoordinator=DataUpdateCoordinator, UpdateFailed=UpdateFailed,
            CoordinatorEntity=CoordinatorEntity)


_poser_stubs()

from custom_components.botpanel import api as bp_api  # noqa: E402
from custom_components.botpanel import config_flow, coordinator  # noqa: E402
from homeassistant.exceptions import ConfigEntryAuthFailed  # noqa: E402


class _Reponse:
    def __init__(self, status: int, corps=None):
        self.status = status
        self._corps = corps if corps is not None else {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    async def json(self):
        return self._corps


class _Session:
    """Fausse session aiohttp : rend une réponse par clé, note les appels."""

    def __init__(self, reponses: dict[str, _Reponse] | None = None, defaut: _Reponse | None = None):
        self.reponses = reponses or {}
        self.defaut = defaut or _Reponse(200, {})
        self.appels: list[dict] = []

    def request(self, methode, url, headers=None, json=None):
        self.appels.append({"methode": methode, "url": url, "headers": headers or {}, "json": json})
        cle = (headers or {}).get("X-API-Key", "")
        return self.reponses.get(cle, self.defaut)


def _run(coro):
    return asyncio.run(coro)


def test_en_tetes_envoyes():
    session = _Session(defaut=_Reponse(200, {"ok": True}))
    api = bp_api.BotpanelApi(session, "http://bp:8080/", "bp_abc")
    _run(api.ping())
    appel = session.appels[0]
    assert appel["url"] == "http://bp:8080/api/integration/ping"
    assert appel["headers"]["Authorization"] == "Bearer bp_abc"
    assert appel["headers"]["X-API-Key"] == "bp_abc"


@pytest.mark.parametrize("statut,erreur", [
    (401, bp_api.BotpanelAuthError),
    (403, bp_api.BotpanelForbiddenError),
    (429, bp_api.BotpanelRateLimitError),
])
def test_statuts_traduits(statut, erreur):
    api = bp_api.BotpanelApi(_Session(defaut=_Reponse(statut)), "http://bp", "bp_x")
    with pytest.raises(erreur):
        _run(api.state())


def test_message_403_nomme_le_droit():
    api = bp_api.BotpanelApi(_Session(defaut=_Reponse(403)), "http://bp", "bp_x")
    with pytest.raises(bp_api.BotpanelForbiddenError, match="notifications"):
        _run(api.notifications())


def test_401_declenche_la_reauth():
    hass = types.SimpleNamespace()
    api = bp_api.BotpanelApi(_Session(defaut=_Reponse(401)), "http://bp", "bp_revoquee")
    coord = coordinator.BotpanelCoordinator(hass, api)
    with pytest.raises(ConfigEntryAuthFailed):
        _run(coord._async_update_data())


def test_429_garde_les_dernieres_valeurs():
    hass = types.SimpleNamespace()
    api = bp_api.BotpanelApi(_Session(defaut=_Reponse(429)), "http://bp", "bp_x")
    coord = coordinator.BotpanelCoordinator(hass, api)
    coord.data = {"notifications": [], "state": {"sent_today": 3}, "cle": {}}
    assert _run(coord._async_update_data())["state"]["sent_today"] == 3


def test_donnees_contiennent_la_cle():
    hass = types.SimpleNamespace()
    session = _Session(defaut=_Reponse(200, {"ok": True, "cle": {"nom": "Home Assistant", "droits": ["integration"]}}))
    coord = coordinator.BotpanelCoordinator(hass, bp_api.BotpanelApi(session, "http://bp", "bp_x"))
    data = _run(coord._async_update_data())
    assert data["cle"]["nom"] == "Home Assistant"


def test_un_seul_appel_et_ancien_botpanel_en_trois():
    corps = {"cle": {"nom": "HA"}, "state": {"sent_today": 3}, "notifications": [{"slug": "porte"}]}
    session = _Session(defaut=_Reponse(200, corps))
    assert _run(bp_api.BotpanelApi(session, "http://bp", "bp_x").tout()) == corps
    assert [a["url"] for a in session.appels] == ["http://bp/api/integration/tout"]

    class _Ancien(_Session):                      # avant la 2.10.0 : /tout n'existe pas
        def request(self, methode, url, headers=None, json=None):
            super().request(methode, url, headers, json)
            fin = url.rsplit("/", 1)[1]
            if fin == "tout":
                return _Reponse(404)
            return _Reponse(200, {"cle": corps["cle"]} if fin == "ping" else corps[fin])

    session = _Ancien()
    coord = coordinator.BotpanelCoordinator(types.SimpleNamespace(), bp_api.BotpanelApi(session, "http://bp", "bp_x"))
    assert _run(coord._async_update_data()) == corps
    assert len(session.appels) == 4


def _flow(session, entry_data=None):
    flow = config_flow.BotpanelConfigFlow()
    flow.hass = types.SimpleNamespace(session=session)
    if entry_data is not None:
        flow.entry = types.SimpleNamespace(data=dict(entry_data))
    return flow


def test_reauth_nouvelle_cle_verifiee_puis_enregistree():
    session = _Session(reponses={"bp_neuve": _Reponse(200, {"ok": True}), "bp_fausse": _Reponse(401)})
    flow = _flow(session, {"base_url": "http://bp:8080", "api_key": "bp_ancienne"})

    res = _run(flow.async_step_reauth({}))
    assert res["type"] == "form" and res["step_id"] == "reauth_confirm"

    res = _run(flow.async_step_reauth_confirm({"api_key": "bp_fausse"}))
    assert res["errors"] == {"base": "invalid_auth"}
    assert flow.entry.data["api_key"] == "bp_ancienne"  # rien d'enregistré

    res = _run(flow.async_step_reauth_confirm({"api_key": "bp_neuve"}))
    assert res["type"] == "abort"
    assert flow.entry.data["api_key"] == "bp_neuve"
    assert session.appels[-1]["url"] == "http://bp:8080/api/integration/ping"


def test_ajout_refuse_une_cle_sans_droit():
    session = _Session(defaut=_Reponse(403))
    res = _run(_flow(session).async_step_user({"base_url": "http://bp", "api_key": "bp_x"}))
    assert res["errors"] == {"base": "forbidden"}
