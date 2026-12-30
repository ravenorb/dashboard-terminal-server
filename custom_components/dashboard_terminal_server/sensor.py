from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime

from .entity import TerminalEntity, register


class Reading(TerminalEntity, SensorEntity):
    @property
    def device_class(self):
        return {
            "last_connected": SensorDeviceClass.TIMESTAMP,
            "uptime": SensorDeviceClass.DURATION,
        }.get(self.key)

    @property
    def native_unit_of_measurement(self):
        return UnitOfTime.SECONDS if self.key == "uptime" else None

    @property
    def native_value(self):
        value = self.row.get(self.key)
        if self.key == "last_connected" and value:
            return datetime.fromisoformat(value)
        return value


async def async_setup_entry(hass, entry, async_add_entities):
    register(
        entry,
        async_add_entities,
        lambda c, uid: [
            Reading(c, uid, "current", "Current dashboard"),
            Reading(c, uid, "uptime", "Session uptime"),
            Reading(c, uid, "last_connected", "Last connected"),
        ],
    )
