#!/usr/bin/env bash
# Bootstrap windowshift on a Google Cloud Always Free e2-micro VM (Debian 12 / Ubuntu 24.04).
# Run as your normal non-root SSH user (uses sudo only for OS packages).

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CONFIG_DIR="${HOME}/.config/windowshift"
CONFIG_FILE="${CONFIG_DIR}/config.toml"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"

echo "==> [1/6] Installing OS prerequisites (python3, curl, ca-certificates, git, nodejs/npm)"
sudo apt-get update -qq
sudo apt-get install -y -qq python3 python3-pip python3-venv curl ca-certificates git nodejs npm

echo "==> [2/6] Installing OpenAI Codex CLI (user-local npm prefix)"
mkdir -p "${HOME}/.local"
npm config set prefix "${HOME}/.local"
export PATH="${HOME}/.local/bin:${PATH}"
if ! command -v codex >/dev/null 2>&1; then
  npm install -g @openai/codex
else
  echo "    codex already installed: $(codex --version)"
fi

echo "==> [3/6] Installing Google Antigravity CLI (agy)"
if ! command -v agy >/dev/null 2>&1; then
  curl -fsSL https://antigravity.google/cli/install.sh | bash
else
  echo "    agy already installed: $(agy --version)"
fi

echo "==> [4/6] Installing windowshift in editable/user mode"
python3 -m pip install --user --break-system-packages --no-deps -e "${REPO_DIR}" 2>/dev/null \
  || python3 -m pip install --user --no-deps -e "${REPO_DIR}"

echo "==> [5/6] Initializing config at ${CONFIG_FILE}"
mkdir -p "${CONFIG_DIR}"
chmod 700 "${CONFIG_DIR}"
if [ ! -f "${CONFIG_FILE}" ]; then
  "${HOME}/.local/bin/windowshift" init --config "${CONFIG_FILE}"
  chmod 600 "${CONFIG_FILE}"
else
  echo "    Keeping existing ${CONFIG_FILE}"
fi

echo "==> [6/6] Enabling user systemd timer (runs 24/7 with no SSH session)"
mkdir -p "${SYSTEMD_USER_DIR}"
cp "${REPO_DIR}/deploy/systemd/windowshift.service" "${SYSTEMD_USER_DIR}/windowshift.service"
cp "${REPO_DIR}/deploy/systemd/windowshift.timer" "${SYSTEMD_USER_DIR}/windowshift.timer"

sudo loginctl enable-linger "${USER}"
systemctl --user daemon-reload
systemctl --user enable --now windowshift.timer

echo ""
echo "=================================================================="
echo "Bootstrap complete! Next steps (one-time OAuth logins):"
echo ""
echo "  1. Authenticate Codex (headless device flow):"
echo "       codex login --device-auth"
echo "       codex login status"
echo ""
echo "  2. Authenticate Antigravity CLI (out-of-band OAuth URL):"
echo "       agy"
echo ""
echo "  3. Customize your start time & timezone:"
echo "       windowshift schedule --config ${CONFIG_FILE} --tz America/Lima --start 06:00"
echo ""
echo "  4. Verify everything end-to-end:"
echo "       windowshift doctor --config ${CONFIG_FILE}"
echo "       windowshift ping --all --config ${CONFIG_FILE}"
echo "       systemctl --user status windowshift.timer"
echo "=================================================================="
