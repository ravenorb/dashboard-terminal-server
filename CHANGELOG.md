# Changelog

## 0.1.2 · TLS diagnostics

- The connection log now distinguishes unsupported protocols, client protocol version alerts and missing shared ciphers. The app log includes a fixed reason code for each. The RDP port, TLS requirements and stored profiles are unchanged.

## 0.1.1 · Connection diagnostics

- Added a live, admin-only connection log to the Terminals page and structured RDP events to the app log. It distinguishes incoming TCP connections, TLS selection and completion, recognized certificate and protocol errors, rejected logins, and session activity.
- Only fixed event categories and selected metadata are forwarded. The console retains 100 events in memory until restart. No changes to RDP security, stored profiles, ports or the companion integration are required.

## 0.1.0 · Pilot

- Added the amd64 Supervisor app, admin-only Ingress console, TLS xRDP and isolated Xorg, Openbox and Chromium sessions.
- Added persistent per-account profiles, browser recovery, session telemetry, disconnect timeouts and resource controls.
- Added the optional Home Assistant integration, per-terminal devices, nine entities and seven actions, including prioritized temporary dashboards.
- Added Docker and FreeRDP acceptance tests, UI and policy tests, a Core smoke test, configuration examples and operating guides.
- Fixed stale Chromium profile locks across container replacement and manual restoration of overlapping overrides during initial testing.

See [verification and open hardware checks](docs/resources.md).
