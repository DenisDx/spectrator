#!/bin/bash
# Run agent exactly like cron would (but now)

set -e

AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$AGENT_DIR"

# Load environment variables from .env file if it exists
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

echo "=== Cron-Style Run: Spectator Agent ==="
echo "Time: $(date)"
echo "Simulating cron execution..."
echo ""

# Check current status first
echo "📊 Current Status:"
if [ -f "last_check.txt" ]; then
    LAST_CHECK=$(cat last_check.txt | cut -d. -f1)
    LAST_TIME=$(date -d "@$LAST_CHECK" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "unknown")
    NOW=$(date +%s)
    MINS_AGO=$(( (NOW - LAST_CHECK) / 60 ))
    echo "  Last check: $LAST_TIME ($MINS_AGO minutes ago)"
    
    if [ $MINS_AGO -lt 55 ]; then
        echo "  ⚠️  Would normally skip (needs 55+ minutes)"
        echo "  But continuing anyway (cron-style override)..."
    fi
else
    echo "  No previous check recorded"
fi

echo ""
echo "=== Executing (Cron Style) ==="

# Simulate cron environment
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export HOME="${HOME:?HOME is not set. Define it in .env or the environment}"
export LOGNAME="${LOGNAME:?LOGNAME is not set. Define it in .env or the environment}"
export USER="${USER:?USER is not set. Define it in .env or the environment}"
export SHELL="/bin/bash"

# Run exactly like cron would
echo "Running: ./run_isolated.sh"
echo ""

# Capture output like cron would
{
    echo "=== Cron-Style Execution Started at $(date) ==="
    echo ""
    ./run_isolated.sh
    echo ""
    echo "=== Cron-Style Execution Completed at $(date) ==="
} >> cron_manual.log 2>&1

# Also show output to terminal
tail -20 cron_manual.log

echo ""
echo "=== Cron-Style Run Complete ==="
echo "Output saved to: cron_manual.log"
echo "Next scheduled cron run: $(date -d '+1 hour' '+%H:00')"