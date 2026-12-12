#!/bin/sh
# Run a command in a clean environment for v0.6 Phase B (PB-G0a section 9, item 2).
# The private project-files folder is replaced by an empty tmpfs in a private mount
# namespace; the run stops unless the folder is verified empty. Linux only.
#
#   scripts/phaseb/run_clean.sh python -m pytest -q
#
# PHASEB_PRIVATE_DIR overrides the folder to hide (default /mnt/project-files).
set -eu
dir="${PHASEB_PRIVATE_DIR:-/mnt/project-files}"
target="$(readlink -f "$dir" 2>/dev/null || echo "$dir")"
exec unshare -rm sh -c '
  set -eu
  target="$1"; shift
  if [ -e "$target" ]; then mount -t tmpfs -o size=1m,ro tmpfs "$target"; fi
  n=0
  if [ -d "$target" ]; then n=$(ls -A "$target" | wc -l); fi
  log="clean-env: $target entries=$n at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "$log" >&2
  if [ "$n" -ne 0 ]; then echo "clean-env: folder not empty, stopping" >&2; exit 3; fi
  export PHASEB_CLEAN_ENV_LOG="$log"
  export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0="*"
  exec "$@"
' clean-env "$target" "$@"
