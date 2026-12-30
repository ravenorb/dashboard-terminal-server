"""Configuration and session policy. Deliberately independent of Linux and HA."""

import re
import time
from urllib.parse import urlsplit

ACTIONS = {
    "navigate",
    "refresh",
    "display_temporary_dashboard",
    "restore_previous_dashboard",
    "restart_browser",
    "disconnect",
    "display_notification",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, low, high, field):
    require(type(value) is int and low <= value <= high, f"{field} must be {low}–{high}")
    return value


def label(value, field, limit=64):
    require(
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value.isprintable()
        and value == value.strip(),
        f"Invalid {field}",
    )
    return value


def url(value, relative=True):
    label(value, "URL", 2048)
    require("\\" not in value and " " not in value and not value.startswith("//"), "Invalid URL")
    if relative and value.startswith("/"):
        return value
    parsed = urlsplit(value)
    require(
        parsed.scheme in ("http", "https")
        and parsed.hostname
        and parsed.username is None
        and parsed.port != 0,
        "Use HTTP(S) without embedded credentials",
    )
    return value


def terminal(data):
    require(
        isinstance(data, dict)
        and set(data) <= {"name", "username", "dashboard", "group", "dashboards", "timeout"},
        "Unexpected terminal fields",
    )
    user = label(data.get("username"), "username", 31)
    require(re.fullmatch("[a-z][a-z0-9_-]*", user) and user != "all", "Invalid username")
    home = url(data.get("dashboard"))
    choices = data.get("dashboards", {})
    require(isinstance(choices, dict) and len(choices) <= 32, "Expected a dashboard map")
    choices = {label(k, "dashboard name"): url(v) for k, v in choices.items()}
    if home not in choices.values():
        require("Home" not in choices, "Home must match the default dashboard")
        choices = {"Home": home, **choices}
    require(
        len(set(choices.values())) == len(choices) and len(choices) <= 32,
        "Use at most 32 unique destinations",
    )
    return dict(
        username=user,
        name=label(data.get("name"), "friendly name"),
        group=label(data.get("group", "default"), "group"),
        dashboard=home,
        dashboards=choices,
        timeout=integer(data.get("timeout", 0), 0, 86400, "timeout"),
    )


def options(data):
    require(
        isinstance(data, dict)
        and set(data)
        <= {
            "ha_url",
            "rdp_host",
            "session_timeout",
            "max_sessions",
            "session_memory_mb",
            "renderer_limit",
            "terminals",
        },
        "Unknown server option",
    )
    host = label(data.get("rdp_host", "homeassistant.local"), "certificate host", 253)
    require(
        all(
            re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
            for part in host.split(".")
        ),
        "Use IPv4 or DNS name",
    )
    entries = data.get("terminals", [])
    require(isinstance(entries, list), "Expected a terminal list")
    seeds = [terminal(t) for t in entries]
    require(len({t["username"] for t in seeds}) == len(seeds), "Duplicate username")
    origin = url(data.get("ha_url", "http://homeassistant.local:8123"), False).rstrip("/")
    parsed = urlsplit(origin)
    require(
        not (parsed.path or parsed.query or parsed.fragment), "Use a bare Home Assistant origin"
    )
    return dict(
        ha_url=origin,
        rdp_host=host,
        session_timeout=integer(data.get("session_timeout", 600), 1, 86400, "timeout"),
        max_sessions=integer(data.get("max_sessions", 10), 1, 50, "sessions"),
        session_memory_mb=integer(data.get("session_memory_mb", 0), 0, 65536, "memory"),
        renderer_limit=integer(data.get("renderer_limit", 3), 1, 32, "renderer limit"),
        terminals=seeds,
    )


class Screen:
    def __init__(self, config, clock=time.monotonic):
        self.clock = clock
        self.started = clock()
        self.config = config
        self.base = self.default()
        self.overrides = {}
        self.sequence = 0
        self.offline = self.started
        self.connected = self.healthy = False
        self.resolution = self.shown = None
        self.rss = self.cpu = 0
        self.sent = None

    def default(self):
        return next(
            k for k, v in self.config["dashboards"].items() if v == self.config["dashboard"]
        )

    def winner(self):
        now = self.clock()
        self.overrides = {i: item for i, item in self.overrides.items() if item[1] > now}
        return max(self.overrides, key=lambda i: (self.overrides[i][0], i), default=None)

    def current(self):
        key = self.winner()
        return self.overrides[key][2] if key is not None else self.base

    def destination(self, origin, name=None):
        path = self.config["dashboards"][name or self.current()]
        return origin + path if path.startswith("/") else path

    def apply(self, action, payload):
        if action == "navigate":
            self.base = payload["dashboard"]
        elif action == "display_temporary_dashboard":
            require(len(self.overrides) < 128, "Too many overrides")
            self.sequence += 1
            self.overrides[self.sequence] = (
                payload.get("priority", 0),
                self.clock() + payload.get("duration", 30),
                payload["dashboard"],
            )
        elif action == "restore_previous_dashboard":
            active = self.winner()
            self.overrides.pop(active, None)

    def observe(self, connected):
        changed = connected != self.connected
        if changed and not connected:
            self.offline = self.clock()
        self.connected = connected
        return changed

    def expired(self, default):
        return not self.connected and self.clock() - self.offline >= (
            self.config["timeout"] or default
        )


def select_targets(inventory, payload):
    target = payload.get("target")
    require(isinstance(target, dict) and len(target) == 1, "Specify one target")
    kind, name = next(iter(target.items()))
    require(kind in ("username", "group") or (kind == "all" and name is True), "Invalid target")
    matches = [u for u, cfg in inventory.items() if kind == "all" or cfg[kind] == name]
    require(matches, "No matching terminals")
    action = payload.get("action")
    require(isinstance(action, str) and action in ACTIONS, "Unknown action")
    if action in ("navigate", "display_temporary_dashboard"):
        key = label(payload.get("dashboard"), "dashboard")
        require(
            all(key in inventory[u]["dashboards"] for u in matches), "Unknown dashboard for target"
        )
    if action == "display_notification":
        label(payload.get("message"), "message", 500)
    integer(payload.get("priority", 0), 0, 1000, "priority")
    integer(payload.get("duration", 30), 1, 86400, "duration")
    return matches
