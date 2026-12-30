"""Classify upstream events without forwarding arbitrary client-controlled text."""

import ipaddress
import json
import re
from collections import deque
from datetime import UTC, datetime

RECENT = deque(maxlen=100)


def log(event, **fields):
    item = dict(time=datetime.now(UTC).isoformat(), event=event, **fields)
    print(json.dumps(item), flush=True)
    if event.startswith("rdp_") or event in {
        "connected",
        "disconnected",
        "session_start",
        "session_end",
        "agent_lost",
        "session_limit",
        "browser_retry",
        "ready",
    }:
        RECENT.appendleft(item)


def client_address(line):
    peer = re.search(r"connection accepted from (?:\[([0-9a-fA-F:.]+)\]|([0-9.]+)):\d+", line)
    if not peer:
        return None
    try:
        address = ipaddress.ip_address(peer[1] or peer[2])
    except ValueError:
        return None
    return str(getattr(address, "ipv4_mapped", None) or address)


def classify(line):
    """Return fixed identifiers only. Ignore AF_UNIX connections and unrelated logs."""
    if ip := client_address(line):
        return "rdp_incoming", {"source": ip}
    text = line.lower()
    if "tls connection established from" in text:
        version = re.search(r"TLSv1\.[23]", line)
        return "rdp_tls_established", {"protocol": version[0]} if version else {}
    for marker, reason in (
        ("no shared cipher", "no_shared_cipher"),
        ("unsupported protocol", "unsupported_protocol"),
        ("alert protocol version", "peer_version_alert"),
    ):
        if marker in text:
            return "rdp_tls_incompatible", {"reason": reason}
    for event, markers in (
        ("rdp_listening", ("listening to port 3389",)),
        ("rdp_tls_required", ("client did not request tls", "server requires tls")),
        ("rdp_certificate_unreadable", ("cannot accept tls connections",)),
        (
            "rdp_certificate_rejected",
            (
                "alert unknown ca",
                "alert bad certificate",
                "alert certificate unknown",
                "alert certificate expired",
            ),
        ),
        ("rdp_tls_failed", ("ssl_accept:", "unable to negotiate a tls connection")),
        ("rdp_tls_selected", ("selected [ssl]",)),
        (
            "rdp_login_rejected",
            (
                "authfail:",
                "pam_authenticate failed",
                "authentication failure",
                "login failed for user",
                "access denied for user",
            ),
        ),
        ("rdp_login_accepted", ("login was successful - creating session",)),
        (
            "rdp_session_unavailable",
            (
                "max concurrent session",
                "maxsessions limit",
                "no display in range",
                "x server could not be started",
            ),
        ),
        ("rdp_negotiation_failed", ("xrdp_iso_incoming failed", "xrdp_sec_incoming failed")),
        ("browser_retry", ('"event": "browser_retry"',)),
    ):
        if any(marker in text for marker in markers):
            return event, {}
    return None


async def capture(stream):
    # Read blocks so an oversized line cannot interrupt monitoring or block xRDP.
    pending = b""
    while block := await stream.read(16384):
        lines = (pending + block).split(b"\n")
        pending = lines.pop()[:8192]
        for raw in lines:
            result = classify(raw[:8192].decode("utf-8", errors="replace"))
            if result:
                event, fields = result
                log(event, **fields)
