#!/usr/bin/env bash
# NexusDeck Simulator - One-Click Launcher for Linux
# Starts the companion server + native desktop window (no browser tab)
set -e

echo "========================================"
echo "NexusDeck Studio Launcher"
echo "========================================"
echo

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: Python 3 is not installed or not in PATH"
    echo "Install it with: sudo apt install python3 python3-venv python3-pip"
    exit 1
fi

echo "[1/3] Checking Python dependencies..."
cd "$(dirname "$0")/server"

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# shellcheck disable=SC1091
source venv/bin/activate

echo "Installing dependencies..."
pip install -q -r requirements.txt

echo
echo "[2/3] Starting NexusDeck Companion in desktop mode..."
echo "A NexusDeck window will open. The server also listens on"
echo "http://localhost:8765 for the ESP32 and optional browser access."
echo

python3 server.py
