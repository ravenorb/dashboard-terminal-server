"""Load actual Core platform classes and action registrations without a site config."""

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.core import HomeAssistant

from custom_components.dashboard_terminal_server import (
    ACTIONS,
    DOMAIN,
    async_setup,
    binary_sensor,
    button,
    config_flow,
    select,
    sensor,
)


async def smoke():
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        assert await async_setup(hass, {})
        assert all(hass.services.has_service(DOMAIN, key) for key in ACTIONS)
        assert config_flow.Flow.VERSION == 1

        class Coordinator:
            data = {
                20000: {
                    "name": "Lab",
                    "username": "lab",
                    "healthy": True,
                    "connected": True,
                    "uptime": 20,
                    "current": "Home",
                    "dashboards": {"Home": "/home"},
                }
            }
            last_update_success = True

            def async_add_listener(self, listener):
                return lambda: None

        class Entry:
            runtime_data = Coordinator()

            def async_on_unload(self, func):
                pass

        entities = []
        for platform in (binary_sensor, sensor, button, select):
            await platform.async_setup_entry(hass, Entry(), entities.extend)
        assert len({e.unique_id for e in entities}) == 9
        assert all(e.available for e in entities)
        assert entities[0].is_on and entities[2].native_value == "Home"
        assert entities[-1].options == ["Home"]
        print("Core smoke passed: seven actions and nine entity classes/instances")
        await hass.async_stop(force=True)


asyncio.run(smoke())
