from homeassistant.components.select import SelectEntity

from .entity import TerminalEntity, register


class Dashboard(TerminalEntity, SelectEntity):
    @property
    def options(self):
        return list(self.row.get("dashboards", {}))

    @property
    def current_option(self):
        return self.row.get("current")

    @property
    def available(self):
        return super().available and self.row.get("uptime") is not None

    async def async_select_option(self, option):
        await self.command("navigate", dashboard=option)


async def async_setup_entry(hass, entry, async_add_entities):
    register(
        entry,
        async_add_entities,
        lambda c, uid: [
            Dashboard(c, uid, "select", "Dashboard"),
        ],
    )
