#!/usr/bin/env bash
# Everything Agent Team needs on a fresh Debian or Ubuntu machine. Runs once when a Codespace is made.
set -euo pipefail
cd "$(dirname "$0")/.."
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq || true   # one broken extra package list must not stop the rest
sudo apt-get install -yqq bubblewrap iptables postgresql python3-venv curl git
# Agent commands run in these groups, and the firewall in lib/sandbox.py goes by them.
for g in agentbox agentnet; do sudo groupadd -f "$g"; sudo usermod -aG "$g" "$(id -un)"; done
# Newer Ubuntu stops bubblewrap from making its own file view unless this is off.
if [ -e /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]; then sudo sysctl -qw kernel.apparmor_restrict_unprivileged_userns=0 || true; fi
npm ci --no-audit --no-fund
command -v google-chrome >/dev/null || sudo env "PATH=$PATH" node_modules/.bin/playwright-core install --with-deps chrome
(cd panel && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
command -v claude >/dev/null || [ -x ~/.local/bin/claude ] || curl -fsSL https://claude.ai/install.sh | bash
git config --global user.name >/dev/null || git config --global user.name "Agent Team"
git config --global user.email >/dev/null || git config --global user.email "agent-team@localhost"
