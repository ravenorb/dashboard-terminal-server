#!/usr/bin/env bash
set -euo pipefail
# Use a dedicated runner. No ports are published on the host.
id=dts-$$
work=$(mktemp -d)
finish() {
  docker logs "$id" 2>&1 | grep -E 'event|Error|failed|Fatal' | tail -80 || true
  docker rm -f "$id" "$id-client" >/dev/null 2>&1 || true
  docker network rm "$id" >/dev/null || true
  docker volume rm "$id" >/dev/null || true
  rm -rf "$work"
}
trap finish EXIT
bash tests/seccomp.sh "$work/seccomp.json"
docker network create --subnet=172.30.32.0/24 "$id" >/dev/null
docker volume create "$id" >/dev/null
printf '%s\n' '{"rdp_host":"172.30.32.3","ha_url":"http://172.30.32.2:8000","session_timeout":35}' > "$work/options.json"
docker build -t dts-client - <<'EOF'
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends freerdp3-x11 xvfb xauth python3 ca-certificates
EOF
docker run -d --name "$id-client" --network "$id" --ip 172.30.32.2 \
  -v "$PWD/tests:/tests:ro" dts-client sleep 1200 >/dev/null
boot() {
  docker run -d --name "$id" --security-opt "seccomp=$work/seccomp.json" --network "$id" --ip 172.30.32.3 \
    -v "$PWD/custom_components/dashboard_terminal_server:/client:ro" \
    -v "$PWD/tests/security.py:/security.py:ro" \
    -v "$id:/data" -v "$work/options.json:/data/options.json:ro" dts >/dev/null
}
client() {
  docker exec "$id-client" xvfb-run -a python3 -u /tests/live.py "$@"
}
boot
client first &
testpid=$!
count=0
for i in {1..150}; do
  if [ "$count" -lt 3 ] && docker exec "$id-client" test -e /tmp/measure; then
    echo "CGROUP sample $(docker exec "$id" cat /sys/fs/cgroup/memory.current) bytes"
    count=$((count+1))
    sleep 4
  fi
  if docker exec "$id-client" test -e /tmp/crash; then
    docker exec "$id-client" cat /tmp/check | docker exec -i "$id" python3 /security.py
    docker exec "$id" python3 -c '
import psutil
for p in psutil.process_iter(["uids","name","cmdline"]):
    if p.info["uids"].real == 20000 and p.info["name"] == "chromium" and "--kiosk" in (p.info["cmdline"] or []):
        p.kill()
        print("Killed browser PID", p.pid)
        break
else:
    raise SystemExit("Chromium not found")'
    break
  fi
  kill -0 "$testpid" 2>/dev/null || break
  sleep 1
done
wait "$testpid"
docker logs "$id"
docker stop -t 20 "$id" >/dev/null
docker rm "$id" >/dev/null
boot
client second
docker exec "$id" python3 -c '
import psutil
assert not any(p.uids().real >= 20000 and p.status() != "zombie" for p in psutil.process_iter())'
echo 'RDP acceptance passed'
