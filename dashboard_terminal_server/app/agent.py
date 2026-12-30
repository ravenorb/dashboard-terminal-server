"""Runs entirely as the RDP user. Chromium talks only over inherited pipes."""

import fcntl
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

QUIET = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def launch():
    # Only the descriptor ends passed by Popen survive. Duplicate above 4
    # before mapping to Chromium's fixed read and write descriptors.
    fd = int(sys.argv[2])
    peer = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 5)
    os.dup2(peer, 3)
    os.dup2(peer, 4)
    if fd > 4:
        os.close(fd)
    os.execv(
        "/usr/lib/chromium/chromium",
        [
            "chromium",
            "--remote-debugging-pipe",
            "--kiosk",
            "--no-first-run",
            "--disable-session-crashed-bubble",
            "--no-default-browser-check",
            "--disable-dev-shm-usage",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-extensions",
            "--disable-breakpad",
            "--password-store=basic",
            "--ozone-platform=x11",
            "--user-data-dir=" + os.path.expanduser("~/profile"),
            "--renderer-process-limit=" + sys.argv[3],
            "about:blank",
        ],
    )


class Browser:
    process = None
    pipe = None

    def start(self, limit):
        self.pipe, child = socket.socketpair()
        with child:
            fd = child.fileno()
            self.process = subprocess.Popen(
                [sys.executable, "-Es", __file__, "launch", str(fd), str(limit)],
                pass_fds=(fd,),
                start_new_session=True,
                **QUIET,
            )
        self.serial = 0
        self.buf = b""
        self.session = None
        self.page = None
        end = time.monotonic() + 12
        while time.monotonic() < end:
            pages = self.call("Target.getTargets")["targetInfos"]
            for item in pages:
                if item["type"] == "page":
                    self.page = item["targetId"]
                    self.session = self.call(
                        "Target.attachToTarget", targetId=self.page, flatten=True
                    )["sessionId"]
                    return
            time.sleep(0.2)
        raise TimeoutError

    def call(self, method, **params):
        self.serial += 1
        msg = dict(id=self.serial, method=method, params=params)
        if self.session and not method.startswith(("Target.", "Browser.")):
            msg["sessionId"] = self.session
        self.pipe.settimeout(8)
        self.pipe.sendall(json.dumps(msg).encode() + b"\0")
        deadline = time.monotonic() + 8
        while True:
            while b"\0" not in self.buf:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or len(self.buf) > 4_000_000:
                    raise TimeoutError
                self.pipe.settimeout(remaining)
                block = self.pipe.recv(65536)
                if not block:
                    raise EOFError
                self.buf += block
            raw, self.buf = self.buf.split(b"\0", 1)
            reply = json.loads(raw)
            if reply.get("id") == self.serial:
                if "error" in reply:
                    raise RuntimeError
                return reply["result"]

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(6)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
        if self.pipe:
            self.pipe.close()
        self.process = None

    def execute(self, command):
        op = command["op"]
        if op == "navigate":
            self.call("Target.activateTarget", targetId=self.page)
            result = self.call("Page.navigate", url=command["url"])
            if result.get("errorText"):
                raise RuntimeError
        elif op == "refresh":
            self.call("Page.reload")
        elif op == "display_notification":
            # Text is a JSON string passed to textContent, never HTML.
            js = """(function(text,ms) {
              document.getElementById('dts-banner')?.remove();
              const box=document.createElement('div');
              box.id='dts-banner';
              box.setAttribute('role','alert');
              box.textContent=text;
              box.style.cssText='position:fixed;top:2vh;left:5%;right:5%;padding:1em;background:#102443;color:white;font:bold 2rem sans-serif;text-align:center;z-index:2147483647;overflow-wrap:anywhere;border-radius:12px;pointer-events:none';
              document.documentElement.append(box);
              setTimeout(()=>box.remove(),ms);
            })"""
            self.call(
                "Runtime.evaluate",
                expression=js
                + "("
                + json.dumps(command["message"])
                + ","
                + str(command["duration"] * 1000)
                + ")",
            )


def main():
    lock = open(os.environ["XDG_RUNTIME_DIR"] + "/session.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    # Chromium treats an old lock from another container hostname as a
    # remote browser. Clean it only on first launch in a new container,
    # as the profile owner, under the exclusive UID lock.
    marker = Path(os.environ["XDG_RUNTIME_DIR"]) / "initialized"
    if not marker.exists():
        profile = Path.home() / "profile"
        for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            (profile / name).unlink(missing_ok=True)
        marker.touch()
    sock = socket.socket(socket.AF_UNIX)
    sock.connect("/run/dts/agent.sock")
    stream = sock.makefile("rb", buffering=0)

    def send(**fields):
        sock.sendall(json.dumps(fields).encode() + b"\n")

    send(display=int(os.environ["DISPLAY"].split(":")[-1].split(".")[0]))
    limit = json.loads(stream.readline())["limit"]
    wm = subprocess.Popen(["openbox", "--config-file", "/etc/xdg/openbox/terminal.xml"], **QUIET)
    subprocess.run(["xset", "s", "off"], **QUIET)
    browser = Browser()
    delay, retry, poll, size_at = 1, 0, 0, 0
    resolution = shown = None
    active = None
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while wm.poll() is None:
            now = time.monotonic()
            try:
                if browser.process is None and now >= retry:
                    browser.start(limit)
                    if active:
                        browser.execute(active)
                        shown = active["name"]
                if now >= poll:
                    if now >= size_at:
                        output = subprocess.check_output(["xrandr", "--current"], timeout=3)
                        match = re.search(rb"current (\d+) x (\d+)", output)
                        resolution = (
                            " × ".join(x.decode() for x in match.groups()) if match else None
                        )
                        size_at = now + 5
                    if browser.process:
                        browser.call("Runtime.evaluate", expression="1")
                        delay = 1
                    send(healthy=bool(browser.process), resolution=resolution, shown=shown)
                    poll = now + 2
                ready = select.select([sock], [], [], 0.5)[0]
                if not ready:
                    continue
                block = stream.readline()
                if not block:
                    return
                cmd = json.loads(block)
                if cmd["op"] == "shutdown":
                    return
                if cmd["op"] == "disconnect":
                    subprocess.run(["xrdp-dis"], timeout=4, **QUIET)
                elif cmd["op"] == "restart_browser":
                    browser.stop()
                    shown, retry = None, 0
                    send(healthy=False, resolution=resolution, shown=None)
                else:
                    if cmd["op"] == "navigate":
                        active = cmd
                    if browser.process:
                        browser.execute(cmd)
                        if cmd["op"] == "navigate":
                            shown = cmd["name"]
                            send(healthy=True, resolution=resolution, shown=shown)
            except (
                OSError,
                RuntimeError,
                EOFError,
                TimeoutError,
                subprocess.SubprocessError,
            ) as exc:
                print(
                    json.dumps(
                        {"event": "browser_retry", "reason": type(exc).__name__, "delay": delay}
                    ),
                    flush=True,
                )
                browser.stop()
                shown = None
                send(healthy=False, resolution=resolution, shown=None)
                retry = time.monotonic() + delay
                delay = min(30, delay * 2)
    finally:
        browser.stop()
        wm.terminate()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        launch()
    main()
