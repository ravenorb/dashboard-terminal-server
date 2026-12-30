# Dashboard Terminal Server

Run separate Chromium kiosks for RDP thin clients on an amd64 Home Assistant OS host. Add a connection on each terminal, sign in once to its assigned site, and reuse its private browser profile on subsequent sessions. No client OS changes or separate desktop server are required.

[![Verify](https://github.com/ravenorb/dashboard-terminal-server/actions/workflows/test.yml/badge.svg)](https://github.com/ravenorb/dashboard-terminal-server/actions/workflows/test.yml)

**Pilot release.** Test on an isolated host before relying on this for daily use. See [measurements and verification boundaries](docs/resources.md). Use a trusted LAN or VPN. Keep the RDP port off the public internet.

| Part | Where it runs | What it does |
| --- | --- | --- |
| [App / add-on](dashboard_terminal_server) | Supervisor | xRDP over TLS, Xorg, Openbox, Chromium, session monitoring, profiles and the Ingress admin console |
| [Optional integration](custom_components/dashboard_terminal_server) | Home Assistant Core | A device and nine entities per terminal, plus seven actions for automations |

## Install the app

1. On a backed-up amd64 **test** host, open [Add repository](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fravenorb%2Fdashboard-terminal-server). Alternatively open Settings → Apps (formerly Add-ons) → App store → ⋮ → Repositories. Add this URL.

   ```text
   https://github.com/ravenorb/dashboard-terminal-server
   ```
2. Refresh the store, open **Dashboard Terminal Server** and choose **Install**. Supervisor builds the Debian image on the host. Leave protection enabled. Start on boot is deliberately off for the pilot.
3. Before first start, set `rdp_host` to the exact IPv4 address or DNS name that clients will enter. Set `ha_url` to the Home Assistant origin reachable from the container, including scheme and port. Prefer HTTPS. Use the **Network** control for the host port. The default mapping is `3389/tcp: 3389`.
4. Optionally paste [the full options example](examples/options.yaml) before first start. It creates locked accounts. After initialization the Ingress inventory owns terminal settings. Start the app, open Web UI as an administrator, and set each password through **Edit terminal** or use **Add terminal**. Never put passwords in YAML.
5. Download the trust certificate under **Server settings**. Follow [ThinOS and FreeRDP setup](docs/thinos.md). Sign in to each dashboard using an appropriate limited account. Check reconnect and monitor host memory before enabling more sessions or automatic startup.

[App options and operations](dashboard_terminal_server/DOCS.md) · [Architecture](docs/architecture.md) · [Security](SECURITY.md) · [Troubleshooting](docs/troubleshooting.md)

## Install the optional integration

The app runs without a custom component. To add devices and actions, use a shell with Git and write access to the test Core configuration directory. Set `HA_CONFIG` to the directory containing `configuration.yaml`. These commands refuse to overwrite an existing component.

```sh
git clone https://github.com/ravenorb/dashboard-terminal-server.git
cd dashboard-terminal-server
export HA_CONFIG=/config
test -f "$HA_CONFIG/configuration.yaml" &&
  mkdir -p "$HA_CONFIG/custom_components" &&
  test ! -e "$HA_CONFIG/custom_components/dashboard_terminal_server" &&
  cp -R custom_components/dashboard_terminal_server "$HA_CONFIG/custom_components/"
```

Restart **Core on the test system** through Settings → System, or run `ha core restart` there. Under app **Server settings**, generate a token. In Settings → Devices & services → Add integration → Dashboard Terminal Server enter the internal host, SHA-256 fingerprint and token. Do not enter a scheme or port. The token appears only once. Use **Reconfigure** after rotating it or renewing the leaf certificate. Only one server per Core instance is supported.

The integration polls every five seconds. Each account gets connection and browser-health binary sensors, current dashboard, uptime and last-connected sensors, a dashboard selector, and refresh, restart browser and disconnect buttons. Browser health measures renderer responsiveness. The dashboard name is the last destination dispatched successfully by the agent. Neither proves that a website authenticated or that a video is playing.

## Automate a doorbell

In **Edit terminal**, add `Doorbell = /cameras/doorbell` to every member of `house`. Match the capitalization exactly. Use the real path of your camera view.

```yaml
action: dashboard_terminal_server.display_temporary_dashboard
data:
  group: house
  dashboard: Doorbell
  duration: 30
  priority: 20
```

Use exactly one of `username: kitchen`, `group: house` or `all: true` in each action's data. All named destinations must exist on every selected terminal. Inactive sessions are skipped. A request with no eligible session fails. Notifications and navigation are asynchronous. Actions require admin authorization when invoked directly by a user.

| Action under `dashboard_terminal_server` | Additional data |
| --- | --- |
| `navigate` | `dashboard` changes the base destination |
| `refresh` | None |
| `display_temporary_dashboard` | `dashboard`, `duration` in seconds (1–86400, default 30), `priority` (0–1000, default 0) |
| `restore_previous_dashboard` | Removes the current winning override |
| `restart_browser` | Restarts Chromium with its existing profile |
| `disconnect` | Detaches the RDP connection and starts the timeout |
| `display_notification` | Plain `message` and optional `duration` (default 10 seconds in Core) |

Higher priority wins. Newer wins a tie. Timers continue while hidden and restoration skips expired events. A new selection during an override becomes the base when overrides end. Editing a terminal resets its live selection and overrides. A notification is an in-page banner, so navigation can clear it. Never rely on a kiosk as the only alarm channel.

[Complete automations](examples/automations.yaml) · [Build and test commands](docs/testing.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
