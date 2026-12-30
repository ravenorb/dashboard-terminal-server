# Troubleshooting

## Trace one attempt on version 0.1.1 or later

Open **Terminals → Connection log** or **Settings → Apps → Dashboard Terminal Server → Log**. Retry from one client at a time. Ingress shows the latest 100 classified events, refreshed every two seconds while the log is expanded. Entries in the Home Assistant log use UTC. The in-app view uses browser local time. The source IP may be a gateway or proxy. Avoid publishing it with other network details.

| Last relevant event | What to check |
| --- | --- |
| No `rdp_incoming` | Confirm the client can open the mapped TCP port. Compare a second RDP client on the same network. Check VLAN rules, firewall, default gateway, VPN and client isolation. A successful ping alone is inconclusive. |
| `rdp_incoming` only | The TCP connection arrived. Confirm native RDP, no unintended gateway or broker, and TLS support. A TCP-only test can stop here. |
| `rdp_tls_required` or `rdp_tls_incompatible` | Verify client support for TLS 1.2 or 1.3 with RDP. A mandatory NLA-only client cannot use this service. |
| `rdp_certificate_rejected` or `rdp_tls_failed` | Verify the client's clock, exact host identity and trusted CA. Generic TLS failure can also mean the client closed the connection. |
| `rdp_tls_established` | RDP progressed through TLS. Check the client login prompt, server credentials and domain. |
| `rdp_login_rejected` | Confirm the terminal account, not the friendly name or Home Assistant login. Check that it has a password. |
| `session_start` then `browser_retry` | Check Chromium sandbox prerequisites, site reachability, display startup and host resources. |

The classifier recognizes known xRDP messages and never relays arbitrary client-supplied strings. Unsupported upstream messages can be absent. Multiple failures can come from one attempt. Version 0.1.0 only reported session-manager events to Home Assistant. Its internal warning logs are usually in `/var/log/xrdp.log` and `/var/log/xrdp-sesman.log` inside the app container. Updating cannot recover old attempts.

| Symptom | Checks |
| --- | --- |
| Existing Home Assistant host is unstable | Leave the app stopped. Save a backup and inspect Supervisor, Core and host logs for restarts, out-of-memory events, storage errors and available space before adding graphical workloads. This project cannot diagnose an existing crash from RDP telemetry. |
| App missing from the store | Confirm amd64 and Supervisor, add the repository root, reload the store and inspect repository validation logs. Core-only container installs do not run Supervisor apps. |
| Build fails | Check access to Debian package repositories, free disk space and build logs. Rebuild on the test host. |
| Connection refused | Check app logs for the ready event, mapped Network port, LAN firewall and conflicting services. Test a second client on the same network. |
| Certificate or login rejected | Check name versus IP, trusted CA and clock. Use TLS and a blank domain. Verify the account is unlocked and use its RDP password. Confirm the client allows TLS without mandatory NLA. |
| Disconnected immediately | Check max sessions, timeout and RSS limit. Match color depth. A second simultaneous login for a busy profile can be rejected. Look for session_limit, agent_lost or browser_retry. |
| Blank screen or unhealthy browser | Check Xorg, memory, installed Chromium and unprivileged namespace support. Reproduce with the isolated test. Do not disable sandboxing. Confirm the site is reachable from the app network and its HTTPS chain is trusted there. Use a DNS name available inside the container if .local resolution fails. |
| Login required after reconnect | Site token expiry, third-party cookie rules, profile reset and new usernames can all cause this. Check server storage, clock, URL origin and site policy. |
| Selector changes but content is wrong | Check the configured path, site access and whether an override is still active. Browser health only checks the renderer. A working login, notification visibility and live frames need a visual check. |
| Ingress returns 403 | Use an admin account through Open Web UI. Direct access is intentionally refused. |
| Integration cannot connect | Use Server settings → Internal host, no port or scheme. Check internal DNS and the SHA-256 pin. After a renewal or token change use Reconfigure. Avoid exposing 8443 to work around DNS. |
| Alerts skip displays | Confirm the exact group and case-sensitive labels on all targets. A terminal without a live session needs to connect first. A retained disconnected session can receive an alert but nobody sees it until reconnect. |
| Profile clear or account removal fails | Check storage capacity and whether the session is still shutting down. The login can remain locked if cleanup fails. Retry once processes exit, then reset the password from Edit terminal if necessary. |

The manager logs JSON events. Standard xRDP and Xorg diagnostics can also appear. Record app version, event time, firmware version and the failing step. Redact private addresses, names and paths before sharing logs.
