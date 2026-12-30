# Dashboard Terminal Server architecture

## Boundaries

A single Supervisor app runs Debian stable on amd64. Only TCP 3389 is published by default. Supervisor's Network setting owns the host port, so a remap requires no second internal port change. The container has no host mounts beyond private app data, no Docker access and no need for the Home Assistant API. PID 1 reaps orphans. A foreground manager monitors xrdp and sesman and exits on daemon failure for Supervisor watchdog recovery.

A terminal is a stable Linux login and unique numeric UID. Friendly names, group, named destinations, last connection and password hashes live under root-only /data/state. The initial options seed locked accounts. The admin UI subsequently owns this inventory. Persistent homes under /data/homes are mode 0700. No system accounts can log in through PAM. No password travels to a browser process.

## Session lifecycle

1. ThinOS establishes TLS and authenticates with xrdp via sesman and PAM. Force the Xorg backend and ignore client-supplied startup programs. Session allocation matches username with a single permitted color depth policy where applicable. A per-account lock prevents concurrent profile writers.
2. sesman starts Xorg with an X cookie and no TCP listener. The user runs a minimal window manager and Chromium kiosk. A user-side agent controls a private Chromium DevTools pipe. No TCP debugging endpoint exists.
3. A local Unix socket authenticates the agent using kernel peer credentials. The manager tracks actual transport state independently of browser health, keeps last connection time across restarts, and reports process statistics and dimensions. Browser failure triggers bounded restart backoff. A disconnected session remains eligible for reconnect until timeout.
4. Destructive actions first inhibit new logins and terminate the account's processes. Removal and profile reset never operate on another user's path. Profile storage survives a container replacement. Live overrides expire with the session.

## Interfaces

The Ingress HTTP listener accepts only Supervisor's network address. The panel is admin-only. Use relative resources and JSON requests with a custom header for mutations. The separate automation API uses HTTPS, certificate fingerprint pinning and a revocable random bearer credential. It exposes inventory and bounded operations on named, configured destinations. It has no account management endpoints. Neither interface accepts arbitrary script commands.

The optional custom integration in Home Assistant Core polls that internal API, maps devices by stable identity, and dispatches actions. One server supports individual usernames, group names and explicit broadcast. Session state belongs to the app even if Core is temporarily down.

## Arbitration

A session has a base destination plus a set of expiring overrides. Choose the largest (priority, insertion number) among unexpired items. Deadlines use monotonic time and continue while hidden. Manual base changes during an override take effect when the stack clears. Restore removes the winning override only. Persist profiles, never replay stale alerts at boot.

## Acceptance

Run Linux integration tests in disposable containers with generated credentials, synthetic local pages and FreeRDP. Exercise transport, two sessions, reconnection, crash recovery, profile data and cleanup. Record measurements separately from projections. Supervisor, actual ThinOS firmware, touchscreen behavior and real application load require site acceptance.

## Upstream design references

- [App configuration](https://contributors.home-assistant.io/apps/reference/configuration/), [Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) and [Supervisor API](https://developers.home-assistant.io/docs/api/supervisor/endpoints/)
- [xrdp](https://manpages.debian.org/trixie/xrdp/xrdp.ini.5.en.html) and [sesman](https://manpages.debian.org/trixie/xrdp/sesman.ini.5.en.html)
- [Chromium sandbox](https://chromium.googlesource.com/chromium/src/%2B/main/sandbox/linux) and [container namespace requirements](https://playwright.dev/docs/docker)
