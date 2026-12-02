#!/usr/bin/env bash
# scripts/test-workoholic.sh — offline tests for worklog-app.py --service
# workoholic (via scripts/test-workoholic-app.py).
#
# Workoholic is reached through an MCP connector only the agent can call, so
# there is no API to stub: the test plays the agent on the relay directory
# (`--watch` to read the server's requests, `--answer` to answer them).
# Nothing touches the network or the real ~/.config/workoholic. Invoked from
# scripts/verify.sh's "worklog workoholic" section. Cleaned up on exit.

set -uo pipefail
cd "$(git rev-parse --show-toplevel 2>/dev/null || echo .)" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "  (python3 absent — skipping)"; exit 0
fi

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

APP="$PWD/skills/worklog/worklog-app.py" T="$T" HOME="$T" python3 -I scripts/test-workoholic-app.py
