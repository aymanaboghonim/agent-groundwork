#!/usr/bin/env bash
# Scan the whole git history for secrets with gitleaks.
#     scripts/secrets-scan.sh                 stops when it finds one
#     scripts/secrets-scan.sh clean FOLDER    takes each one out of the files in FOLDER, before they are saved in public
# The version and its checksum are pinned in config/gates.json.
set -euo pipefail
cd "$(dirname "$0")/.."

read -r VERSION SHA256 < <(python3 -c '
import json
tool = json.load(open("config/gates.json"))["gitleaks"]
print(tool["version"], tool["sha256"])')

CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/agent-groundwork/gitleaks-$VERSION"
if [ ! -x "$CACHE/gitleaks" ]; then
  if [ "$(uname -sm)" != "Linux x86_64" ]; then
    echo "The pinned gitleaks build is for Linux x86_64 only." >&2
    exit 1
  fi
  TMP=$(mktemp -d)
  trap 'rm -rf "$TMP"' EXIT
  curl --fail --silent --show-error --location --max-time 120 --output "$TMP/gitleaks.tar.gz" \
    "https://github.com/gitleaks/gitleaks/releases/download/v$VERSION/gitleaks_${VERSION}_linux_x64.tar.gz"
  echo "$SHA256  $TMP/gitleaks.tar.gz" | sha256sum --check --quiet
  mkdir -p "$CACHE"
  tar -xzf "$TMP/gitleaks.tar.gz" -C "$CACHE" gitleaks
fi

if [ "${1:-}" = clean ]; then
  REPORT=$(mktemp)
  for _ in 1 2 3; do # taking one out can uncover another
    # Exit code 0 also with a finding: here it is work to do, not a failure. Another error still stops this script.
    "$CACHE/gitleaks" dir --no-banner --log-level error --exit-code 0 --timeout 120 --report-format json --report-path "$REPORT" "$2"
    python3 - "$REPORT" <<'EOF'
import json
import sys
from pathlib import Path

found = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for one in sorted(found, key=lambda one: -len(one["Secret"])):
    file = Path(one["File"])
    file.write_bytes(file.read_bytes().replace(one["Secret"].encode(), b"TAKEN-OUT"))
print(f"Taken out: {len(found)}, from {sorted({Path(one['File']).name for one in found})}")
EOF
  done
  # Still found: the secret is written in code, for example base64, so the text above was not there. Then the file goes.
  "$CACHE/gitleaks" dir --no-banner --log-level error --exit-code 0 --timeout 120 --report-format json --report-path "$REPORT" "$2"
  python3 -c '
import json, sys
from pathlib import Path
for name in {one["File"] for one in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))}:
    Path(name).write_text("This file held something that looks like a secret, so it was not saved.\n", encoding="utf-8")
    print("Not saved:", name)' "$REPORT"
  rm -f "$REPORT"
  # Look again: what is still there must not be saved.
  exec "$CACHE/gitleaks" dir --no-banner --redact --log-level error --timeout 120 "$2"
fi

"$CACHE/gitleaks" git --no-banner --redact --timeout 120 .
