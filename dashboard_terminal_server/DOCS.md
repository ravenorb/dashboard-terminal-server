# Using Dashboard Terminal Server

## Before starting

Use an amd64 test machine with spare RAM. Keep the app protected and use a firewall or VPN to restrict RDP. Open **Configuration** before the first start. Use the host address the thin clients will actually type.

| Option | Default | Meaning |
| --- | --- | --- |
| `rdp_host` | homeassistant.local | IPv4 address or DNS certificate identity. Restarting with a new identity changes the certificate pin. |
| `ha_url` | http://homeassistant.local:8123 | Base origin for paths beginning with one slash. Prefer a trusted HTTPS URL. |
| `session_timeout` | 600 | Disconnected lifetime in seconds, 1–86400 |
| `max_sessions` | 10 | Maximum live Xorg sessions, 1–50, including waiting disconnects |
| `session_memory_mb` | 0 | Disconnect and end a session above this sampled sum of process RSS in MiB. Zero disables the cutoff. |
| `renderer_limit` | 3 | Chromium soft renderer process target, 1–32 |
| `terminals` | [] | First-run seed only. Each entry requires name, username, dashboard and group. |

Set the equivalent of `rdp_port: 3389` through **Network → 3389/tcp**. Supervisor owns the mapping. A host mapping of 3390 means connect to `host:3390`. The container still listens on 3389. Do not add another port option to YAML.

## Manage screens

### Troubleshoot a connection

Expand **Connection log** on the Terminals page and retry once from the client. The newest event is first. While open, it checks every two seconds. Look for the client's source address and the time of the attempt. Nearby events may belong to different clients. The view retains up to 100 events in memory and resets at app startup. Home Assistant also receives structured events in the app's **Log** tab. Share only the relevant event names and times when seeking help.

If no incoming event appears, verify the address, mapped TCP port and route from that client. If the connection arrives but TLS fails, check certificate enrollment, clock, client security mode and TLS support. If login fails, use the assigned RDP username with a blank domain and its own password. A successful login followed by session loss points to graphical startup or resource limits.

Open Web UI as a Home Assistant administrator. Add a unique lowercase RDP username, friendly name, group and password of 12–128 printable characters within 128 UTF-8 bytes. Use a different strong secret per terminal. Usernames are immutable. Create a new account to change one. The timeout field in a terminal overrides the server timeout, with zero inheriting it.

Enter a default URL such as `/dashboard-kitchen/home` or `https://gncmfg.com/kiosk`. For multiple destinations use one line per entry.

```text
Home = /dashboard-kitchen/home
Doorbell = /cameras/doorbell
Production = https://gncmfg.com/kiosk
```

The default gets the name Home if you omit it from the list. Use the same label across a group to target different per-terminal URLs. A group is a routing label and provides no access control. Configure accounts and site permissions independently.

**Server settings** shows app defaults, the CA certificate download and integration pairing information. Generating a token revokes the previous one. Store it only in the integration form. The browser profile is not cleared on logout or timeout. **Clear profile** immediately ends the session, deletes the whole terminal home including cookies and storage, and retains the RDP account. **Remove terminal** also deletes the account. Neither can be undone from the UI.

A disconnected session can keep consuming resources. Use the timeout, capacity and RSS controls conservatively. Reconnect with the same RDP user and color depth. Restarting the app ends all live sessions. Reconnect to start fresh Xorg sessions with saved profiles.

[Full guide and installation](https://github.com/ravenorb/dashboard-terminal-server) · [ThinOS](https://github.com/ravenorb/dashboard-terminal-server/blob/main/docs/thinos.md) · [Troubleshooting](https://github.com/ravenorb/dashboard-terminal-server/blob/main/docs/troubleshooting.md)
