#!/usr/bin/env bash
# Unattended NIIMBOT B1 setup and recovery (same as rescan-and-add-printer.sh --auto):
#   - no NIIMBOT queue yet: scan (3 attempts by default) and create it
#   - queue paused: rescan and resume it once the printer is reachable again
#   - queue fine: nothing to do
# Options are passed through: --queue NAME, --tries N.
exec "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/rescan-and-add-printer.sh" --auto "$@"
