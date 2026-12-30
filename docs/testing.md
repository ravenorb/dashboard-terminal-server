# Reproducible test lab

Use a clean Linux amd64 development host with Git, Docker Engine, Bash, curl, sha256sum, Node 22+ and Python 3.13 or newer. There is no dependency on a running Home Assistant installation or physical thin client. The lab creates its own bridge on 172.30.32.0/24 to exercise the real Supervisor source-address check. Use a separate host where that subnet is free. Never run the lab on a Supervisor machine.

```bash
git clone https://github.com/ravenorb/dashboard-terminal-server.git
cd dashboard-terminal-server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q custom_components dashboard_terminal_server
npm install --no-save playwright
npx playwright install --with-deps chromium
node tests/ui.cjs
docker run --rm -v "$PWD:/src:ro" --entrypoint python ghcr.io/home-assistant/home-assistant:stable /src/tests/core.py
docker build --pull -t dts dashboard_terminal_server
bash tests/rdp.sh
```

The UI suite uses test-only routed responses to exercise rendering, validation and command dispatch. The Core smoke uses real Core classes with a small test coordinator. It does not install the integration into a working site. The Linux suite creates isolated disposable server and client containers. It seeds temporary credentials, imports the generated CA into the disposable client, uses FreeRDP 3 and Xvfb and checks actual browser requests to a local test fixture. The only persistence shared across server replacements is the test volume. The script removes the containers, network and volume on exit. No container port is published. Local Docker images remain available.

Search the Linux job log for `MEASURED` (per-UID sums of process RSS and CPU) and `CGROUP sample` (whole container bytes). Use the same runner class, resolution, dashboard and sampling interval for comparisons. Startup and cache effects matter.

## Supervisor and device acceptance checklist

- Install from the repository on a backed-up amd64 test system. Check protection mode, boot, watchdog, options form, nondefault external port and Ingress under both an administrator and an ordinary HA user.
- Add a terminal, assign another view and test CA enrollment on the target ThinOS version. Check that an untrusted certificate fails and existing saved RDP connections remain usable. Test connection manager exit, full screen, pointer, touch, keyboard, resize and session return.
- Verify two real HA logins with different permissions, external MTS authentication and token refresh after a cold boot. Check that the screen does not expose desktop controls. Try a profile reset only on disposable accounts.
- Pair Core, verify all nine entities, add and remove a terminal, rotate the token and reconfigure. Exercise each action against one terminal, a group and all. Trigger overlapping alerts and compare actual screen content to the expected restoration order.
- Record host memory, CPU, latency and frame drops for the actual pages and concurrent camera streams. Exercise idle, disconnect, link failure and recovery over a full duty cycle before enabling automatic boot.
