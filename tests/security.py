"""Run inside a disposable server while both FreeRDP sessions are active."""

import asyncio
import subprocess
import sys
from pathlib import Path

import aiohttp
import psutil

sys.path.insert(0, "/client")
from api import Client, Offline, Rejected


async def main():
    assert not int(
        next(
            line.split()[1]
            for line in Path("/proc/1/status").read_text().splitlines()
            if line.startswith("CapBnd:")
        ),
        16,
    ) & (1 << 21)
    for user, other in (("alpha", 20001), ("bravo", 20000)):
        for folder in (f"/data/homes/{other}/profile", "/data/state"):
            result = subprocess.run(
                ["runuser", "-u", user, "--", "test", "-r", folder], check=False
            )
            assert result.returncode == 1, "Cross-account read permitted"
    renderers = set()
    for p in psutil.process_iter(["cmdline", "uids"]):
        args = p.info["cmdline"] or []
        if "--type=renderer" in args:
            status = Path(f"/proc/{p.pid}/status").read_text()
            assert "Seccomp:\t2" in status and "NoNewPrivs:\t1" in status
            assert "--no-sandbox" not in args
            renderers.add(p.info["uids"].real)
    assert {20000, 20001}.issubset(renderers)
    async with aiohttp.ClientSession() as session:
        async with session.get(
            "http://127.0.0.1:8099/api/terminals", headers={"X-Forwarded-For": "172.30.32.2"}
        ) as response:
            assert response.status == 403
        cfg = dict(
            host="127.0.0.1",
            token=sys.stdin.readline().strip(),
            fingerprint=sys.stdin.readline().strip(),
        )
        client = Client(session, cfg)
        async with session.get(
            client.url + "diagnostics", headers=client.headers, ssl=client.ssl
        ) as response:
            assert response.status == 404
        rows = await client.request()
        assert set(rows) == {20000, 20001}
        assert all("hash" not in row and "password" not in row for row in rows.values())
        for patch, exc in (
            (dict(token="invalid"), Rejected),
            (dict(fingerprint="00" * 32), Offline),
        ):
            try:
                await Client(session, {**cfg, **patch}).request()
            except exc:
                continue
            raise AssertionError("Expected pin or token rejection")
        try:
            await client.request(dict(action="remove", username="alpha"))
        except Rejected:
            pass
        else:
            raise AssertionError("Automation credential accepted an administrative action")
        assert (
            await client.request(
                dict(action="display_notification", target={"all": True}, message="API test")
            )
        )["applied"] == ["alpha", "bravo"]
    print("API restrictions, HTTPS pin, UID isolation and renderer seccomp checks passed")


asyncio.run(main())
