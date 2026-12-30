"""Pinned HTTPS client. Redirects are never followed with a bearer token."""

import re

from aiohttp import ClientError, ClientTimeout, Fingerprint

DOMAIN = "dashboard_terminal_server"


class Offline(Exception):
    """Transport or protocol failure."""


class Rejected(Exception):
    """Authorization or action rejected."""


class Client:
    def __init__(self, session, config):
        self.session = session
        host = config["host"].strip()
        pin = config["fingerprint"].strip().replace(":", "")
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", host) or not re.fullmatch("[0-9a-fA-F]{64}", pin):
            raise ValueError
        self.url = f"https://{host}:8443/api/"
        self.ssl = Fingerprint(bytes.fromhex(pin))
        self.headers = {"Authorization": "Bearer " + config["token"].strip()}

    async def request(self, data=None):
        try:
            async with self.session.request(
                "GET" if data is None else "POST",
                self.url + ("terminals" if data is None else "action"),
                headers=self.headers,
                ssl=self.ssl,
                allow_redirects=False,
                timeout=ClientTimeout(total=10),
                json=data,
            ) as resp:
                if resp.status in (401, 403):
                    raise Rejected("Check the integration token")
                if resp.status == 400:
                    raise Rejected((await resp.json())["error"])
                if resp.status != 200:
                    raise Offline
                result = await resp.json()
                if data is None:
                    return {row["uid"]: row for row in result["terminals"]}
                return result
        except (ClientError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            raise Offline from exc
