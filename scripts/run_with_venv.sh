#!/bin/bash
# Wrapper script to run Python scripts with virtual environment

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"

# Create venv if it doesn't exist
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip
    pip install -r "$SCRIPT_DIR/requirements.txt"
    echo "Virtual environment created and packages installed"
else
    source "$VENV_DIR/bin/activate"
    # Ensure all packages are installed (in case requirements were updated)
    pip install -q -r "$SCRIPT_DIR/requirements.txt"
fi

# Run the script with all arguments
exec "$VENV_DIR/bin/python" "$@"

