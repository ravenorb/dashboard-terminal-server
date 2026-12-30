# Connect a Dell Wyse terminal

Use a device whose installed ThinOS RDP client supports TLS 1.2 or 1.3, certificate validation and an RDP connection without mandatory CredSSP/NLA. Firmware and broker policies vary. Verify the actual device before ordering or standardizing on one model. No reflashing, packages, or OS modifications are part of this setup.

1. Give the HA host a stable address. Set the app's `rdp_host` to that IPv4 address, or its resolvable DNS name. Check the terminal's date, time and DNS. Never substitute an IP for a DNS-only certificate.
2. From the authenticated Home Assistant Web UI, open **Server settings → Download RDP trust certificate**. Obtain it over a trusted administrative connection. Check its fingerprint before distribution. Only the public CA certificate should leave the app.

   ```sh
   openssl x509 -in dts-ca.crt -noout -subject -dates -fingerprint -sha256
   openssl x509 -in dts-ca.crt -outform der -out dts-ca.cer
   ```
3. Use the terminal's normal certificate manager or Wyse Management Suite trusted-root policy to import the CA. Use DER if the firmware requires it. Verify the fingerprint against your trusted copy. Keep strict/high certificate checking. A trusted private CA can affect other connections, so restrict deployment to the intended terminals. [Dell's Secure RDP guidance](https://www.dell.com/support/manuals/en-us/wyse-d00dx/thinos_8.6.x_rn/supports-secure-rdp?guid=guid-6ea9a232-a2a2-4221-9f15-7e350dd53277&lang=en-us) describes validation behavior on older firmware.
4. In Connection Manager create an additional RDP connection named **Dashboards**. Keep other saved connections intact. Set host, TCP port (3389 by default), local terminal username, empty domain, full screen, native resolution and 32-bit color. Select TLS where offered. Leave remote program and alternate shell empty. Disable clipboard, disks, printers, audio, USB and smart cards. Keep the connection manager accessible. Automatic connection is optional.
5. Authenticate with the terminal's RDP password. Sign in to the site once with a dedicated, restricted site account. Disconnect, then reconnect before timeout. Check that the existing view and uptime persist. After timeout a new session should open the default site using retained cookies, subject to that site's session policy.

A device that only offers classic RDP security or requires NLA cannot use this server as configured. Do not turn off certificate validation or enable classic RDP. Single taps work where firmware maps touch to pointer events. Multi-touch, gestures, rotation, dynamic changes in display size and the exact menu labels depend on the client. Test them separately.

## Independent FreeRDP 3 check

On a disposable Debian 13 client with a graphical session, copy the verified CA to the current directory. Substitute your chosen host and account.

```sh
sudo apt-get update
sudo apt-get install -y freerdp3-x11 ca-certificates
sudo install -m 0644 dts-ca.crt /usr/local/share/ca-certificates/dts.crt
sudo update-ca-certificates
xfreerdp3 /v:homeassistant.local:3389 /u:kitchen /sec:tls /cert:deny /from-stdin:force /bpp:32 /f -clipboard
```

Enter the password at the prompt. Repeat for a second account on another client. This trust-store example changes the test machine's system CA list. Remove that certificate and run `sudo update-ca-certificates --fresh` when retiring the test machine.
