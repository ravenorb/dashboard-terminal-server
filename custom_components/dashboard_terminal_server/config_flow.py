"""Set up the single local server or replace its certificate pin and token."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DOMAIN, Client, Offline, Rejected


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._form("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._form("reconfigure", user_input)

    async def _form(self, step, data):
        entry = self._get_reconfigure_entry() if step == "reconfigure" else None
        errors = {}
        if data:
            try:
                await Client(async_get_clientsession(self.hass), data).request()
            except Rejected:
                errors["base"] = "invalid_auth"
            except (Offline, ValueError):
                errors["base"] = "cannot_connect"
            else:
                if entry:
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Dashboard Terminal Server", data=data)
        defaults = entry.data if entry else {}
        schema = vol.Schema(
            {
                vol.Required("host", default=defaults.get("host", "")): str,
                vol.Required("fingerprint", default=defaults.get("fingerprint", "")): str,
                vol.Required("token"): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors)
