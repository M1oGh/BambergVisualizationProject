#!/usr/bin/env bash
# Starts the Bamberg mini-games (Mac/Linux): run "bash start.sh" in a terminal in this folder.
# First start: installs uv (a small Python manager) if needed, which then sets up Python and all packages.
set -e
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
    if [ ! -x "$HOME/.local/bin/uv" ]; then
        echo "First start: installing uv (needed once, takes a moment)..."
        curl -LsSf https://astral.sh/uv/install.sh | sh
    fi
    export PATH="$HOME/.local/bin:$PATH"
fi

echo "Preparing Python and packages (the first start can take a few minutes)..."
exec uv run --quiet launcher.py
