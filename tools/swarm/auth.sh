#!/usr/bin/env bash
# Signs git in to the swarm's private integration server (a portal on the lead thread's orb).
# Run again whenever fetch or push answers with an HTML sign-in page or a 401/403.
set -euo pipefail
P=https://t-03hgtdo5l9vlfbcrhx7pwmlqm-p24680.onamp.dev
U=$(amp portal login-url "$P/" 2>/dev/null | grep -m1 '^https://')
rm -f "$HOME/.swarm.jar"; curl -fsSL -o /dev/null -c "$HOME/.swarm.jar" "$U"
git config --global "http.$P/.cookieFile" "$HOME/.swarm.jar"
git config --global "http.$P/.saveCookies" true
echo "signed in to $P"
