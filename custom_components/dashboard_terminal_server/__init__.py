"""Native Home Assistant entities and administrative actions."""

import logging
from datetime import timedelta

import voluptuous as vol
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DOMAIN, Client, Offline, Rejected

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.SELECT, Platform.BUTTON]
LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
DURATION = vol.All(vol.Coerce(int), vol.Range(min=1, max=86400))
ACTIONS = {
    "navigate": {vol.Required("dashboard"): cv.string},
    "display_temporary_dashboard": {
        vol.Required("dashboard"): cv.string,
        vol.Optional("duration", default=30): DURATION,
        vol.Optional("priority", default=0): vol.All(vol.Coerce(int), vol.Range(min=0, max=1000)),
    },
    "display_notification": {
        vol.Required("message"): cv.string,
        vol.Optional("duration", default=10): DURATION,
    },
    "restore_previous_dashboard": {},
    "refresh": {},
    "disconnect": {},
    "restart_browser": {},
}


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=5),
            always_update=False,
        )
        self.client = Client(async_get_clientsession(hass), entry.data)

    async def _async_update_data(self):
        try:
            return await self.client.request()
        except (Offline, Rejected) as exc:
            raise UpdateFailed("Check the server, token and certificate pin") from exc

    async def send(self, action, target, **fields):
        try:
            result = await self.client.request({"action": action, "target": target, **fields})
        except Offline as exc:
            raise HomeAssistantError("Terminal server unavailable") from exc
        except Rejected as exc:
            raise HomeAssistantError(str(exc)) from exc
        if result["skipped"]:
            LOGGER.warning("Skipped inactive sessions: %s", result["skipped"])
        await self.async_request_refresh()


def validate_target(data):
    if sum(k in data for k in ("username", "group", "all")) != 1:
        raise vol.Invalid("Choose exactly one username, group or all")
    return data


async def async_setup(hass, config):
    async def handle(call):
        coordinator = hass.data.get(DOMAIN)
        if coordinator is None:
            raise HomeAssistantError("Configure Dashboard Terminal Server first")
        fields = dict(call.data)
        target = {k: fields.pop(k) for k in ("username", "group", "all") if k in fields}
        await coordinator.send(call.service, target, **fields)

    for action, fields in ACTIONS.items():
        schema = vol.All(
            vol.Schema(
                {
                    vol.Optional("username"): cv.string,
                    vol.Optional("group"): cv.string,
                    vol.Optional("all"): vol.In([True]),
                    **fields,
                }
            ),
            validate_target,
        )
        async_register_admin_service(hass, DOMAIN, action, handle, schema=schema)
    return True


async def async_setup_entry(hass, entry):
    coordinator = Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    registry = dr.async_get(hass)

    @callback
    def reconcile():
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            uid = next((v for domain, v in device.identifiers if domain == DOMAIN), None)
            if uid is None:
                continue
            if int(uid) not in coordinator.data:
                registry.async_remove_device(device.id)
            elif device.name != coordinator.data[int(uid)]["name"]:
                registry.async_update_device(device.id, name=coordinator.data[int(uid)]["name"])

    reconcile()
    entry.async_on_unload(coordinator.async_add_listener(reconcile))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hass.data[DOMAIN] = coordinator
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data.pop(DOMAIN, None)
        return True
    return False
