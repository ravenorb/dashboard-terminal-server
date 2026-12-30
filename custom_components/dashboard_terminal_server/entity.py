"""Add devices as they appear, without requiring a Core reload."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import DOMAIN


def register(entry, add_entities, factory):
    coordinator = entry.runtime_data
    known = set()

    @callback
    def discover():
        new = set(coordinator.data) - known
        known.intersection_update(coordinator.data)
        known.update(new)
        if new:
            add_entities([entity for uid in new for entity in factory(coordinator, uid)])

    discover()
    entry.async_on_unload(coordinator.async_add_listener(discover))


class TerminalEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, uid, key, name):
        super().__init__(coordinator)
        self.uid, self.key = uid, key
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(uid))},
            name=self.row["name"],
            manufacturer="Dashboard Terminal Server",
            model="RDP kiosk",
        )

    @property
    def row(self):
        return self.coordinator.data.get(self.uid, {})

    @property
    def available(self):
        return super().available and bool(self.row)

    async def command(self, action, **fields):
        await self.coordinator.send(action, {"username": self.row["username"]}, **fields)
