#!/usr/bin/env bash
# Standalone Docker only. Use a pinned profile with unprivileged namespace
# calls allowed, without adding any capabilities to the container.
set -euo pipefail
curl -fsSL --retry 3 https://raw.githubusercontent.com/microsoft/playwright/v1.55.0/utils/docker/seccomp_profile.json -o "$1"
echo "cc3e61cabda6bbc1e53e54d27ba4d55a9d3be829b6dd1a596f4a7b31b1cc7849  $1" | sha256sum -c -
