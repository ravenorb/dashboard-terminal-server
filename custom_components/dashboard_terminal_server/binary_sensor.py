from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import TerminalEntity, register


class Status(TerminalEntity, BinarySensorEntity):
    @property
    def device_class(self):
        return BinarySensorDeviceClass.CONNECTIVITY if self.key == "connected" else None

    @property
    def is_on(self):
        return self.row.get(self.key)


async def async_setup_entry(hass, entry, async_add_entities):
    register(
        entry,
        async_add_entities,
        lambda c, uid: [
            Status(c, uid, "connected", "Connection"),
            Status(c, uid, "healthy", "Browser healthy"),
        ],
    )
