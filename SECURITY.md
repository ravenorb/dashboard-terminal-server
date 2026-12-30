# Security model

## Network

Publish TCP 3389 only to a trusted, filtered LAN or VPN. The app does not configure your router, client VLAN or firewall. Do not port-forward it from the internet. Use strong unique passwords and upstream connection controls. xRDP uses TLS 1.2/1.3 and local PAM authentication. It does not supply a Windows domain controller, MFA or NLA. No fallback to classic RDP is enabled. Use trusted HTTPS for Home Assistant and external sites. RDP encryption protects only the terminal-to-app leg.

The app generates a private RSA CA and a one-year server certificate with an IP or DNS subject alternative name under `/data/state`. A startup with less than 30 days of leaf validity remaining or a changed host name reissues the leaf. Check dates and schedule maintenance before expiry. Refresh the integration fingerprint after renewal. The CA lasts ten years. Treat its key as a trust anchor. Retire its trust on all devices if the app, keys or backups are compromised.

## Processes and data

- Supervisor gets no request for extra capabilities, full access, host networking, external device mappings, Docker API or Core API permissions. AppArmor stays enabled. The entrypoint also drops SYS_ADMIN from the bounding set. The root manager provisions accounts and certificates and manages the RDP daemons.
- Each terminal uses an unprivileged UID, private home, independent Xorg display and Chromium data directory. Xorg TCP listening, user start scripts, alternate shells, root logins, drive mounts, static clipboard, device and audio channels are disabled. Dynamic channels remain for supported display behavior. The browser control channel is inherited file descriptors, with no TCP debugger. The broker authenticates local agents using SO_PEERCRED.
- Chromium requires unprivileged user namespaces and its own renderer sandbox. Supervisor currently supplies its own [container security options](https://github.com/home-assistant/supervisor/blob/main/supervisor/docker/interface.py). The standalone Docker test uses a hash-checked [Playwright seccomp profile](https://github.com/microsoft/playwright/blob/v1.55.0/utils/docker/seccomp_profile.json) so those namespace calls can work. A host may still restrict them. Do not disable the browser sandbox, AppArmor or Supervisor protection to force a launch.
- Passwords go to chpasswd on standard input. Persistent inventory stores the system password hash and a digest of the integration token. No username or password is embedded in a dashboard login flow. Avoid secret-bearing URLs, including query strings. Session cookies and application storage are sensitive. Chromium uses basic Linux credential storage without a desktop keyring. Assume anyone with root or a backup can recover them. Encrypt backups and host storage. The integration itself needs its token in Core config-entry storage.
- Kiosk mode reduces accidental navigation. It cannot defend against hostile users with a keyboard, a compromised site, container escape, or every browser shortcut. Use dedicated non-admin HA and application accounts. Limit accessible sites and network destinations at the network layer. Do not give an unattended terminal an administrator session. Site permissions still apply to someone physically operating the terminal. Home Assistant dashboard visibility alone is insufficient access control.

## Administrative access

The UI uses Supervisor's admin-only Ingress panel on internal port 8099. Only the actual remote address 172.30.32.2 is accepted. Forwarded headers cannot grant access. Requests that change state require JSON and a custom header. The app uses same-origin assets, no external scripts and no HTTP access logging. Use current Supervisor releases with admin enforcement and review who has administrative access.

The automation listener on internal port 8443 requires HTTPS and a separate revocable bearer token. The integration pins the server certificate and rejects redirects. Automated navigation is limited to configured labels. A token holder can see the inventory and dashboard URLs and control sessions, but cannot create users, change passwords or delete profiles. Avoid publishing either internal port. Review who may operate the select and button entities through Home Assistant. Use admin actions for trusted automations.

## Maintenance and disclosure

Rebuild the image regularly for Debian, Chromium and xRDP fixes. The app does not update packages in a running container. Test upgrades with a backup. For sensitive reports use GitHub private vulnerability reporting if enabled or contact the owner privately. Do not post tokens, profile archives, passwords, private certificates, or sensitive site URLs in public issues.
