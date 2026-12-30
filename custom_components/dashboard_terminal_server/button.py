from homeassistant.components.button import ButtonEntity

from .entity import TerminalEntity, register


class Control(TerminalEntity, ButtonEntity):
    @property
    def available(self):
        if self.key == "disconnect":
            return super().available and self.row.get("connected", False)
        return super().available and self.row.get("uptime") is not None

    async def async_press(self):
        await self.command(self.key)


async def async_setup_entry(hass, entry, async_add_entities):
    register(
        entry,
        async_add_entities,
        lambda c, uid: [
            Control(c, uid, "refresh", "Refresh"),
            Control(c, uid, "restart_browser", "Restart browser"),
            Control(c, uid, "disconnect", "Disconnect session"),
        ],
    )
