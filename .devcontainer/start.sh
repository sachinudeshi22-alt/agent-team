#!/usr/bin/env bash
# Sign in once, then open the control room.
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
if ! claude auth status >/dev/null 2>&1; then
  printf '\nOne step before your first ticket: sign in with your own Claude account.\nOpen the link below, approve, and paste the code back here.\n\n'
  claude auth login || { printf '\nNot signed in. To try again: bash .devcontainer/start.sh\n'; exit 1; }
fi
printf '\nReady. The control room opens in a new tab. If it does not, open the Ports tab below and click the globe next to 4777.\nTo try it: open Tickets, pick "Show which invoices are late", then press Start work.\n\n'
curl -sf -o /dev/null http://localhost:4777/ && { echo "The control room is already running."; exit 0; }
exec python3 team.py panel
