#!/bin/bash

# run.sh - Script to activate the virtual environment and run the TrippleEffect application

echo "--- Starting TrippleEffect Application ---"

# --- Define Virtual Environment Directory ---
VENV_DIR=".venv"

# --- Check if Virtual Environment Exists ---
if [ ! -d "$VENV_DIR" ]; then
    echo "ERROR: Virtual environment '$VENV_DIR' not found."
    echo "Please run the setup script first: ./setup.sh"
    exit 1
fi

# --- Activate Virtual Environment ---
echo "Activating virtual environment..."
source "$VENV_DIR/bin/activate"
if [ $? -ne 0 ]; then
    echo "ERROR: Failed to activate virtual environment."
    echo "Try activating it manually: source $VENV_DIR/bin/activate"
    exit 1
fi
echo "Virtual environment activated."

# --- Round 6i: config.yaml (the bootstrap agents) is not in the repository; without it no agent starts ---
if [ ! -f "config.yaml" ] && [ -f "config.yaml.example" ]; then
    cp "config.yaml.example" "config.yaml"
    echo "NOTE: config.yaml was missing; created it from config.yaml.example (the agents' models are set there)."
fi

# --- Round 5r: keep the computer awake while the framework runs ---
# 2026-11-28 the laptop slept twice during one run (15:47-16:09 and 20:19-22:00): the agents were frozen for 2 h 6 min.
# Where systemd-inhibit is allowed without a password, the framework runs under it; the lock ends with the program.
# Closing a laptop's lid may still suspend it (logind's lid switch ignores this lock by default). TE_INHIBIT_SLEEP=0 = off.
INHIBIT=()
if [ "${TE_INHIBIT_SLEEP:-1}" != "0" ] && command -v systemd-inhibit >/dev/null 2>&1; then
    # stdin from /dev/null: no password prompt (polkit's terminal agent needs a terminal); timeout: never hang here
    if timeout 5 systemd-inhibit --what=sleep:idle --who=TrippleEffect --why="check" --mode=block true </dev/null >/dev/null 2>&1; then
        INHIBIT=(systemd-inhibit --what=sleep:idle --who=TrippleEffect --why="TrippleEffect run: agents at work" --mode=block)
        echo "Sleep is blocked while TrippleEffect runs (systemd-inhibit; TE_INHIBIT_SLEEP=0 allows sleep)."
    else
        echo "NOTE: systemd-inhibit is not allowed here: the computer may sleep during a run (see README, Quick Start)."
    fi
fi

# --- Run the Application ---
echo "Launching TrippleEffect (uvicorn src.main:app)..."
# Run uvicorn directly, omitting --log-level to use default/root logger config
# Pass any arguments passed to run.sh directly to the uvicorn command
"${INHIBIT[@]}" "$VENV_DIR/bin/python" -m src.main --host 0.0.0.0 --port 8000 "$@"

# --- Check Exit Status (Optional) ---
EXIT_STATUS=$?
if [ $EXIT_STATUS -ne 0 ]; then
    echo "WARNING: Application exited with status $EXIT_STATUS."
fi

# --- Deactivate (Optional - Usually happens when shell exits anyway) ---
# echo "Deactivating virtual environment..."
# deactivate

echo "--- TrippleEffect Application Finished ---"

exit $EXIT_STATUS
