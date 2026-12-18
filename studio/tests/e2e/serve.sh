#!/usr/bin/env bash
# Starts the built Studio for end-to-end tests on a freshly generated workspace.
# Usage: serve.sh <fixture|empty> <port>
# The fixture workspace is produced by the real harness with the scripted provider (no network, no API keys).
set -euo pipefail
kind="$1"; port="$2"
root="$(cd "$(dirname "$0")/../../.." && pwd)"
python="${STUDIO_PYTHON:-$root/.venv/bin/python}"
ws="$(mktemp -d "${TMPDIR:-/tmp}/studio-e2e-$kind.XXXXXX")"
rmdir "$ws"
cd "$root"
if [ "$kind" = "empty" ]; then
  PYTHONPATH="src:." "$python" -m tests.studio.workspace "$ws" --empty >/dev/null
else
  PYTHONPATH="src:." "$python" -m tests.studio.workspace "$ws" >/dev/null
fi
exec "$python" -m ctf_phantom.cli studio --results-dir "$ws" --host 127.0.0.1 --port "$port"
