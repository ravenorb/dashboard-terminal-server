"""Dashboard Terminal Server. Linux session broker and disjoint HTTP interfaces."""

import asyncio
import hashlib
import json
import os
import re
import secrets
import signal
import socket
import struct
import subprocess
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

import psutil
from aiohttp import web
from diagnostics import RECENT, capture, log
from model import Screen, integer, options, require, select_targets, terminal
from storage import RUN, STATE, Store, run, tls

STATIC = Path(__file__).parent / "static"


def transports():
    """Only connected streams count. The listening socket survives disconnect."""
    active = {}
    for line in Path("/proc/net/unix").read_text().splitlines():
        parts = line.split()
        if len(parts) == 8 and parts[4:6] == ["0001", "03"]:
            match = re.search(r"/(\d+)/xrdp_display_(\d+)$", parts[-1])
            if match:
                active[tuple(map(int, match.groups()))] = parts[6]
    return active


def resources():
    usage = {}
    for proc in psutil.process_iter(["uids", "memory_info", "cpu_percent"]):
        info = proc.info
        if info["uids"] and info["memory_info"]:
            total = usage.setdefault(info["uids"].real, [0, 0])
            total[0] += info["memory_info"].rss
            total[1] += info["cpu_percent"] or 0
    return usage


def send(screen, op, **fields):
    screen.writer.write(json.dumps(dict(op=op, **fields)).encode() + b"\n")


class Broker:
    def __init__(self, cfg, store, fingerprint):
        self.cfg, self.store, self.fingerprint = cfg, store, fingerprint
        self.live = {}
        self.busy = set()
        self.lock = asyncio.Lock()

    def inventory(self):
        rows = []
        for user, account in self.store.accounts.items():
            screen = self.live.get(user)
            rows.append(
                dict(
                    **account["config"],
                    uid=account["uid"],
                    locked=account["hash"].startswith("!"),
                    last_connected=account["last_connected"],
                    connected=bool(screen and screen.connected),
                    healthy=bool(screen and screen.healthy),
                    uptime=int(time.monotonic() - screen.started) if screen else None,
                    resolution=screen.resolution if screen else None,
                    current=screen.shown if screen else None,
                    memory_mb=screen.rss if screen else 0,
                    cpu=screen.cpu if screen else 0,
                )
            )
        return rows

    def sync(self, s):
        current = s.current()
        key = (current, s.destination(self.cfg["ha_url"], current))
        if s.sent != key:
            send(s, "navigate", name=key[0], url=key[1])
            s.sent = key

    async def agent(self, reader, writer):
        user = s = None
        try:
            peer = writer.get_extra_info("socket").getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, 12
            )
            _, uid, _ = struct.unpack("3i", peer)
            hello = json.loads(await asyncio.wait_for(reader.readline(), 5))
            display = integer(hello["display"], 10, 63, "display")
            user = next((u for u, a in self.store.accounts.items() if a["uid"] == uid), None)
            require(user and user not in self.live and user not in self.busy, "Invalid peer")
            s = Screen(self.store.accounts[user]["config"])
            s.writer, s.display, s.inode = writer, display, None
            self.live[user] = s
            log("session_start", user=user, display=display)
            send(s, "configure", limit=self.cfg["renderer_limit"])
            self.sync(s)
            while line := await asyncio.wait_for(reader.readline(), 60):
                status = json.loads(line)
                s.healthy = status.get("healthy") is True
                size = status.get("resolution")
                s.resolution = (
                    size if isinstance(size, str) and re.fullmatch(r"\d+ × \d+", size) else None
                )
                shown = status.get("shown")
                s.shown = shown if shown in s.config["dashboards"] else None
        except (ConnectionError, ValueError, KeyError, TypeError, TimeoutError):
            log("agent_lost", user=user)
        finally:
            if s and self.live.get(user) is s:
                del self.live[user]
                log("session_end", user=user)
            writer.close()

    async def monitor(self):
        sample = 0
        while True:
            active = transports()
            usage = None
            if self.live and time.monotonic() >= sample:
                usage = await asyncio.to_thread(resources)
                sample = time.monotonic() + 5
            for user, s in list(self.live.items()):
                if user in self.busy or s.writer.is_closing():
                    continue
                account = self.store.accounts.get(user)
                if not account:
                    s.writer.close()
                    continue
                uid = account["uid"]
                inode = active.get((uid, s.display))
                if s.observe(bool(inode)) or inode != s.inode:
                    s.inode = inode
                    if inode:
                        account["last_connected"] = datetime.now(UTC).isoformat()
                        self.store.save()
                    log("connected" if inode else "disconnected", user=user)
                if usage is not None:
                    rss, cpu = usage.get(uid, [0, 0])
                    s.rss, s.cpu = round(rss / 1048576, 1), round(cpu, 1)
                budget = self.cfg["session_memory_mb"]
                if s.expired(self.cfg["session_timeout"]) or (budget and s.rss > budget):
                    log("session_limit", user=user, memory_mb=s.rss)
                    s.writer.close()
                else:
                    self.sync(s)
            await asyncio.sleep(0.5)

    async def mutate(self, data, admin):
        require(isinstance(data, dict), "Expected an object")
        action = data.get("action")
        accounts = self.store.accounts
        if admin and action == "rotate":
            return {"token": self.store.rotate()}
        if admin and action in ("add", "edit", "remove", "clear"):
            cfg = terminal(data.get("terminal")) if action in ("add", "edit") else None
            user = cfg["username"] if cfg else data.get("username")
            if action == "add":
                require(data.get("password"), "Password required")
                self.store.add(cfg, data["password"])
            else:
                require(user in accounts, "Unknown terminal")
                if action == "edit":
                    if data.get("password"):
                        self.store.password(user, data["password"])
                    accounts[user]["config"] = cfg
                    self.store.save()
                    if s := self.live.get(user):
                        s.config = cfg
                        s.base = s.default()
                        s.overrides.clear()
                        self.sync(s)
                else:
                    self.busy.add(user)
                    try:
                        await asyncio.to_thread(self.store.remove, user, action == "clear")
                        self.store.save()
                    finally:
                        self.busy.discard(user)
            log(action, user=user)
            return {"ok": True}
        targets = select_targets({u: a["config"] for u, a in accounts.items()}, data)
        applied, skipped = [], []
        for user in targets:
            s = self.live.get(user)
            if not s or s.writer.is_closing() or (action == "disconnect" and not s.connected):
                skipped.append(user)
                continue
            if action in ("refresh", "restart_browser", "disconnect"):
                send(s, action)
            elif action == "display_notification":
                send(s, action, message=data["message"], duration=data.get("duration", 30))
            else:
                s.apply(action, data)
                self.sync(s)
            applied.append(user)
        require(applied, "No active sessions for this action")
        log(action, users=applied)
        return dict(applied=applied, skipped=skipped)

    def app(self, admin):
        @web.middleware
        async def protect(request, handler):
            if admin:
                if request.remote != "172.30.32.2":
                    raise web.HTTPForbidden()
            else:
                expected = self.store.data["token_hash"]
                auth = request.headers.get("Authorization", "")
                if not (
                    expected
                    and auth.startswith("Bearer ")
                    and secrets.compare_digest(
                        hashlib.sha256(auth[7:].encode()).hexdigest(), expected
                    )
                ):
                    raise web.HTTPUnauthorized()
            if request.method == "POST" and (
                request.content_type != "application/json"
                or (admin and request.headers.get("X-DTS") != "1")
            ):
                raise web.HTTPForbidden()
            try:
                resp = await handler(request)
            except (ValueError, TypeError, KeyError) as exc:
                resp = web.json_response(
                    {"error": str(exc) if type(exc) is ValueError else "Invalid request"},
                    status=400,
                )
            except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
                log("operation_failed", reason=type(exc).__name__)
                resp = web.json_response({"error": "Operation failed. Check app logs."}, status=500)
            resp.headers.update(
                {
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                    "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'",
                }
            )
            return resp

        async def listing(request):
            body = {"terminals": self.inventory()}
            if admin:
                body.update(
                    settings={k: v for k, v in self.cfg.items() if k != "terminals"},
                    fingerprint=self.fingerprint,
                    hostname=socket.gethostname().replace("_", "-"),
                )
            return web.json_response(body)

        async def action(request):
            data = await request.json()
            async with self.lock:
                return web.json_response(await self.mutate(data, admin))

        async def diagnostics(request):
            return web.json_response({"events": list(RECENT)})

        async def asset(request):
            path = request.path
            if path == "/ca.crt":
                return web.Response(
                    body=(STATE / "ca.crt").read_bytes(),
                    headers={"Content-Disposition": 'attachment; filename="dts-ca.crt"'},
                )
            return web.FileResponse(STATIC / ("index.html" if path == "/" else path[1:]))

        app = web.Application(middlewares=[protect], client_max_size=65536)
        app.router.add_get("/api/terminals", listing)
        app.router.add_post("/api/action", action)
        if admin:
            app.router.add_get("/api/diagnostics", diagnostics)
            for path in ("/", "/app.js", "/style.css", "/ca.crt"):
                app.router.add_get(path, asset)
        return app


async def main():
    os.umask(0o077)
    for key in ("SUPERVISOR_TOKEN", "HASSIO_TOKEN"):
        os.environ.pop(key, None)
    cfg = options(json.loads(Path("/data/options.json").read_text()))
    store = Store(cfg["terminals"])
    ctx, fingerprint = tls(cfg["rdp_host"])
    broker = Broker(cfg, store, fingerprint)
    ini = Path("/etc/xrdp/sesman.ini")
    ini.write_text(
        re.sub(r"MaxSessions=\d+", "MaxSessions=" + str(cfg["max_sessions"]), ini.read_text())
    )
    Path("/run/xrdp").mkdir(exist_ok=True)
    Path("/run/xrdp").chmod(0o755)
    if Path("/usr/share/xrdp/socksetup").exists():
        run("/bin/sh", "/usr/share/xrdp/socksetup")
    if not Path("/etc/xrdp/rsakeys.ini").exists():
        run("xrdp-keygen", "xrdp", "/etc/xrdp/rsakeys.ini")
    for stale in ("xrdp.pid", "xrdp-sesman.pid"):
        (Path("/run/xrdp") / stale).unlink(missing_ok=True)
    sock = RUN / "agent.sock"
    sock.unlink(missing_ok=True)
    listener = await asyncio.start_unix_server(broker.agent, path=sock, limit=4096)
    sock.chmod(0o666)
    runners = []
    for admin, port, context in [(True, 8099, None), (False, 8443, ctx)]:
        runner = web.AppRunner(broker.app(admin), access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", port, ssl_context=context).start()
        runners.append(runner)
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    os.umask(0o022)
    procs = [
        await asyncio.create_subprocess_exec(name, "--nodaemon", stdout=asyncio.subprocess.PIPE)
        for name in ("xrdp-sesman", "xrdp")
    ]
    tasks = [asyncio.create_task(p.wait()) for p in procs]
    tasks.extend(asyncio.create_task(capture(p.stdout)) for p in procs)
    tasks.extend([asyncio.create_task(broker.monitor()), asyncio.create_task(stop.wait())])
    log("ready", terminals=len(store.accounts))
    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    listener.close()
    for s in list(broker.live.values()):
        send(s, "shutdown")
    for _ in range(70):
        if not broker.live:
            break
        await asyncio.sleep(0.1)
    for runner in runners:
        await runner.cleanup()
    for proc in reversed(procs):
        with suppress(ProcessLookupError):
            proc.terminate()
    await asyncio.gather(*(p.wait() for p in procs))
    if not stop.is_set():
        for task in done:
            task.result()
        raise SystemExit("Required service stopped")


if __name__ == "__main__":
    asyncio.run(main())
