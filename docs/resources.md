# Resource consumption and verification report

## Two-session sample

[GitHub Actions run 52693291956, Linux job](https://github.com/ravenorb/dashboard-terminal-server/actions/runs/52693291956/job/163074956797) built commit `33db8da` on an amd64 Ubuntu runner. Two Debian FreeRDP 3 clients negotiated 1280 × 720 with distinct accounts. Each Chromium kiosk opened a tiny local HTML page that reads and writes localStorage and reports the result to the test driver. The figures below are three snapshots roughly five seconds apart. Session ages were 7–19 seconds. The cgroup and per-user samplers ran independently.

| Sample | Server container memory.current | Alpha summed RSS | Bravo summed RSS | Alpha CPU | Bravo CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 436.6 MiB | 1222.0 MiB | 1214.6 MiB | 7.2% | 0.0% |
| 2 | 435.0 MiB | 1221.9 MiB | 1215.2 MiB | 0.2% | 0.0% |
| 3 | 434.7 MiB | 1222.0 MiB | 1214.9 MiB | 0.0% | 0.4% |

The original container readings in bytes were 457789440, 456134656 and 455819264. Cgroup memory measures the whole server container, including charged cache and shared pages. The separate client container and runner are excluded. The UI and optional per-session cutoff use summed RSS for processes with the account's real UID. Chromium maps shared libraries into multiple processes. Adding RSS counts the same memory repeatedly. Do not add the two UI readings to estimate host RAM. CPU is summed process utilization with 100% representing one logical core. Newly discovered processes may report zero for the first interval.

These short observations are neither peak loads nor capacity promises. Ten is a configurable session ceiling, not a recommendation. Start with one active screen and watch host memory, swap, CPU, temperature and Core latency. Retained disconnected sessions can continue running scripts and decoding video. A short timeout reduces that cost. The renderer parameter is a Chromium hint. The sampled RSS cutoff cannot prevent fast allocation bursts and is not a cgroup hard limit.

## What ran

- Automated validation of options, URL restrictions, target selection, expiry, priority, ties, manual restoration, timeout and packaging.
- Headless UI checks at 1774 × 887 and 390 × 844 using test-only HTTP fixtures. The Core smoke registered seven actions using real Home Assistant classes and created nine entity instances against a test coordinator.
- Real Docker build, TLS FreeRDP sign-ins, rejection of an invalid password, two active Xorg/Chromium sessions, independent localStorage, reconnection with retained session age, group override precedence and return, browser process kill and recovery, scoped disconnect, container replacement using persistent storage, profile reset, timeout and account deletion.
- Live access checks for separate UIDs, renderer seccomp and no-new-privileges flags, cross-account read denial, refusal of a spoofed Ingress source, valid and invalid automation credentials and pins, and denial of account deletion through the automation client.

## Still requires site testing

No live Supervisor installation or Ingress proxy, full Core config-entry lifecycle, Dell Wyse hardware, touch gestures, real Home Assistant or manufacturing application sign-in, physical display quality, ARM64, long-duration stability or ten-session load was verified in this lab. No production environment was used.

Live camera dashboards can require software decoding plus RDP re-encoding for each screen. The container has no GPU or audio device passthrough. Frame rates, latency, image quality and CPU depend on the source codec, view size, animation, network and client firmware. Prefer lower-resolution substreams or periodic stills for previews. Measure simultaneous streams and recovery from unavailable feeds on the actual hardware.
