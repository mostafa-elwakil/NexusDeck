#!/usr/bin/env bash
# NexusDeck - Release Launcher (no Python needed)
# Starts the Companion in desktop mode (native window, no browser tab).
cd "$(dirname "$0")"
chmod +x ./NexusDeckCompanion 2>/dev/null
exec ./NexusDeckCompanion "$@"
