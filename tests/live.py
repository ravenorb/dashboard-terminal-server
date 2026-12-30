"""Acceptance driver. Only runs inside the throwaway FreeRDP client container."""

import http.server
import json
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

IP = "172.30.32.3"
ROOT = "http://" + IP + ":8099"
events = []


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        if self.path.startswith("/proof/"):
            events.append(self.path)
        else:
            self.wfile.write(b"""<title>Isolation test</title><script>
            const old=localStorage.marker || 'empty';
            const page=location.pathname.slice(1);
            fetch('/proof/'+page+'/'+old);
            if(page==='alpha'||page==='bravo') localStorage.marker=page;
            </script>""")

    def log_message(self, *args):
        pass


def api(**fields):
    if not fields:
        return json.load(urllib.request.urlopen(ROOT + "/api/terminals", timeout=5))["terminals"]
    req = urllib.request.Request(
        ROOT + "/api/action",
        json.dumps(fields).encode(),
        {"Content-Type": "application/json", "X-DTS": "1"},
    )
    return json.load(urllib.request.urlopen(req, timeout=15))


def wait(check, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (OSError, IndexError):
            pass
        time.sleep(0.5)
    print("Observed pages", events)
    print("Observed sessions", api())
    raise AssertionError("Timeout waiting for " + str(check.__code__.co_firstlineno))


def connect(name, password):
    proc = subprocess.Popen(
        [
            "xfreerdp3",
            "/v:" + IP,
            "/u:" + name,
            "/sec:tls",
            "/from-stdin:force",
            "/cert:deny",
            "/size:1280x720",
            "/bpp:32",
            "-clipboard",
            "/log-level:ERROR",
        ],
        stdin=subprocess.PIPE,
    )
    proc.stdin.write((password + "\n").encode())
    proc.stdin.close()
    return proc


def action(op, name=None, **args):
    return api(action=op, target={"username": name} if name else {"group": "lab"}, **args)


def ready(n):
    rows = api()
    return len(rows) == 2 and all(
        row["connected"] and row["healthy"] and row["resolution"] and row["current"]
        for row in rows[:n]
    )


wait(lambda: api() is not None)
threading.Thread(
    target=http.server.ThreadingHTTPServer(("0.0.0.0", 8000), Page).serve_forever, daemon=True
).start()
path = Path("/tmp/password")
if sys.argv[1] == "first":
    path.write_text(secrets.token_hex(18))
    urllib.request.urlretrieve(ROOT + "/ca.crt", "/usr/local/share/ca-certificates/dts.crt")
    subprocess.run(["update-ca-certificates"], check=True)
    for name in ("alpha", "bravo"):
        api(
            action="add",
            password=path.read_text(),
            terminal=dict(
                name=name,
                username=name,
                dashboard="/" + name,
                group="lab",
                dashboards={"Home": "/" + name, "Bell": "/bell", "Alarm": "/alarm"},
            ),
        )
    bad = connect("alpha", secrets.token_hex(18))
    time.sleep(6)
    assert not api()[0]["connected"] and not events
    bad.terminate()
    bad.wait(10)
    a = connect("alpha", path.read_text())
    wait(lambda: ready(1) and "/proof/alpha/empty" in events)
    b = connect("bravo", path.read_text())
    wait(lambda: ready(2) and "/proof/bravo/empty" in events)
    time.sleep(7)
    Path("/tmp/measure").touch()
    samples = []
    for i in range(3):
        samples.append(
            [
                {k: r[k] for k in ("username", "cpu", "memory_mb", "resolution", "uptime")}
                for r in api()
            ]
        )
        time.sleep(5)
    print("MEASURED", json.dumps(samples))
    assert all(r["memory_mb"] > 0 for r in samples[-1])
    before = api()[0]
    a.terminate()
    wait(lambda: not api()[0]["connected"])
    a = connect("alpha", path.read_text())
    wait(lambda: ready(2))
    assert api()[0]["uptime"] >= before["uptime"]
    assert api()[0]["last_connected"] != before["last_connected"]
    action("display_temporary_dashboard", dashboard="Alarm", priority=10, duration=6)
    wait(lambda: all(r["current"] == "Alarm" for r in api()))
    action("display_temporary_dashboard", dashboard="Bell", priority=1, duration=2)
    time.sleep(1)
    assert api()[0]["current"] == "Alarm"
    wait(lambda: all(r["current"] == "Home" for r in api()))
    assert not any("/bell/" in e for e in events)
    action("display_notification", message="Lab check")
    action("refresh", "bravo")
    pin = json.load(urllib.request.urlopen(ROOT + "/api/terminals", timeout=5))["fingerprint"]
    token = api(action="rotate")["token"]
    Path("/tmp/check").write_text(token + "\n" + pin + "\n")
    time.sleep(3)
    events.clear()
    Path("/tmp/crash").touch()
    wait(lambda: "/proof/alpha/alpha" in events and ready(2), 65)
    action("disconnect", "bravo")
    wait(lambda: not api()[1]["connected"] and api()[0]["connected"])
    print("Concurrent sessions, reconnect, override and crash checks passed")
else:
    a = connect("alpha", path.read_text())
    wait(lambda: ready(1) and "/proof/alpha/alpha" in events)
    api(action="clear", username="alpha")
    wait(lambda: api()[0]["uptime"] is None)
    a = connect("alpha", path.read_text())
    wait(lambda: ready(1) and "/proof/alpha/empty" in events)
    action("disconnect", "alpha")
    wait(lambda: api()[0]["uptime"] is None, 75)
    api(action="remove", username="alpha")
    assert [r["username"] for r in api()] == ["bravo"]
    print("Container replacement, persistence, profile reset and timeout passed")
