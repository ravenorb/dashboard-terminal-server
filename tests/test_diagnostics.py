import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard_terminal_server/app"))
from diagnostics import RECENT, capture, classify


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "Socket 13: connection accepted from [::ffff:192.0.2.1]:44553",
            ("rdp_incoming", {"source": "192.0.2.1"}),
        ),
        (
            "Socket 12: connection accepted from 192.0.2.3:51223",
            ("rdp_incoming", {"source": "192.0.2.3"}),
        ),
        ("Socket 12: connection accepted from AF_UNIX", None),
        ("Socket 12: connection accepted from 999.2.3.4:44", None),
        ("SSL_accept: alert unknown ca", ("rdp_certificate_rejected", {})),
        (
            "SSL_accept: unsupported protocol",
            ("rdp_tls_incompatible", {"reason": "unsupported_protocol"}),
        ),
        (
            "SSL_accept: tlsv1 alert protocol version",
            ("rdp_tls_incompatible", {"reason": "peer_version_alert"}),
        ),
        (
            "SSL_accept: no shared cipher:private",
            ("rdp_tls_incompatible", {"reason": "no_shared_cipher"}),
        ),
        ("SSL_accept: I/O error", ("rdp_tls_failed", {})),
        (
            "Server requires TLS for security, but the client did not request TLS.",
            ("rdp_tls_required", {}),
        ),
        (
            "TLS connection established from 192.0.2.1 TLSv1.2 with cipher ABC",
            ("rdp_tls_established", {"protocol": "TLSv1.2"}),
        ),
        ("AUTHFAIL: user=untrusted ip=192.0.2.1", ("rdp_login_rejected", {})),
        ("[ERROR] pam_authenticate failed: details", ("rdp_login_rejected", {})),
        ("unknown free text", None),
    ],
)
def test_classification(line, expected):
    assert classify(line) == expected


def test_stream_sanitizes_and_bounds_events(capsys):
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(b"X" * 100000 + b"\n" + b"AUTHFAIL: user=private\n" * 110)
        reader.feed_eof()
        await capture(reader)

    RECENT.clear()
    asyncio.run(run())
    assert len(RECENT) == 100
    assert "private" not in str(RECENT) + capsys.readouterr().out
    RECENT.clear()
