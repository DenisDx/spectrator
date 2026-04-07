#!/bin/bash
# Run Spectator agent with isolated context and persistent memory
# Usage: ./run_isolated.sh [now|status|help]

set -e

AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$AGENT_DIR"

# Load environment variables from .env file if it exists
if [ -f ".env" ]; then
    echo "Loading environment from .env file"
    set -a
    source .env
    set +a
fi

# Default mode
MODE="normal"
FORCE_NOW=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        now|force|immediate)
            MODE="now"
            FORCE_NOW=true
            shift
            ;;
        status|check)
            MODE="status"
            shift
            ;;
        help|--help|-h)
            echo "Usage: $0 [now|status|help]"
            echo ""
            echo "Modes:"
            echo "  now     - Force immediate execution (ignore interval check)"
            echo "  status  - Show agent status without executing"
            echo "  help    - Show this help message"
            echo ""
            echo "If no argument is provided, runs in normal mode (respects interval check)"
            exit 0
            ;;
        *)
            echo "Unknown argument: $1"
            echo "Use '$0 help' for usage information"
            exit 1
            ;;
    esac
done

# Status mode
if [ "$MODE" = "status" ]; then
    echo "=== Spectator Agent Status ==="
    echo "Agent Directory: $AGENT_DIR"
    echo "Time: $(date)"
    echo ""
    
    if [ -f "last_check.txt" ]; then
        LAST_CHECK=$(cat last_check.txt | cut -d. -f1 2>/dev/null || echo "0")
        if [ "$LAST_CHECK" != "0" ]; then
            LAST_TIME=$(date -d "@$LAST_CHECK" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "unknown")
            NOW=$(date +%s)
            MINS_AGO=$(( (NOW - LAST_CHECK) / 60 ))
            echo "Last check: $LAST_TIME ($MINS_AGO minutes ago)"
            
            if [ $MINS_AGO -lt 55 ]; then
                echo "Status: ⏳ Waiting (needs $((55 - MINS_AGO)) more minutes)"
                echo "Use '$0 now' to force immediate execution"
            else
                echo "Status: ✅ Ready for next check"
            fi
        else
            echo "Last check: Never"
            echo "Status: ✅ Ready for first check"
        fi
    else
        echo "Last check: Never"
        echo "Status: ✅ Ready for first check"
    fi
    
    echo ""
    echo "Next scheduled cron run: $(date -d '+1 hour' '+%H:00')"
    exit 0
fi

# Normal or force mode
if [ "$MODE" = "now" ]; then
    echo "=== FORCE MODE: Spectator Agent (Isolated) ==="
    echo "Agent Directory: $AGENT_DIR"
    echo "Time: $(date)"
    echo "Mode: ⚡ FORCE NOW (ignoring interval check)"
    echo ""
    
    # Remove last check file to bypass interval
    if [ -f "last_check.txt" ]; then
        OLD_TIME=$(cat last_check.txt 2>/dev/null | cut -d. -f1)
        if [ -n "$OLD_TIME" ] && [ "$OLD_TIME" != "0" ]; then
            OLD_HUMAN=$(date -d "@$OLD_TIME" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "unknown")
            echo "Bypassing last check from: $OLD_HUMAN"
        fi
        rm -f last_check.txt
        echo "✓ Interval check disabled"
    fi
else
    echo "=== Starting Spectator Agent (Isolated) ==="
    echo "Agent Directory: $AGENT_DIR"
    echo "Time: $(date)"
    echo "Mode: ⏰ NORMAL (respects interval check)"
    echo ""
fi

# Initialize memory system if needed
echo "Initializing memory system..."
if python3 -c "import memory_system" 2>/dev/null; then
    echo "✓ Memory system available"
else
    echo "✗ Memory system not available, but will try to continue"
fi

# Check memory files
echo ""
echo "Memory Files Status:"
if [ -f "memory.pkl" ]; then
    echo "  - memory.pkl: ✓ Exists ($(stat -c%s memory.pkl) bytes)"
else
    echo "  - memory.pkl: ✗ Missing (will be created)"
fi

if [ -f "context.json" ]; then
    echo "  - context.json: ✓ Exists ($(stat -c%s context.json) bytes)"
else
    echo "  - context.json: ✗ Missing (will be created)"
fi

if [ -f "CONTEXT.md" ]; then
    echo "  - CONTEXT.md: ✓ Exists"
else
    echo "  - CONTEXT.md: ✗ Missing (will be created)"
fi

echo ""
echo "=== Executing Main Agent ==="

# Run the main agent
if python3 spectator_v3_fixed.py; then
    echo ""
    echo "=== Agent Execution Complete ==="
    if [ "$MODE" = "now" ]; then
        echo "Status: ⚡ FORCE EXECUTION SUCCESS"
    else
        echo "Status: ✓ NORMAL EXECUTION SUCCESS"
    fi
else
    EXIT_CODE=$?
    echo ""
    echo "=== Agent Execution Failed ==="
    if [ "$MODE" = "now" ]; then
        echo "Status: ⚡ FORCE EXECUTION FAILED (exit code: $EXIT_CODE)"
    else
        echo "Status: ✗ NORMAL EXECUTION FAILED (exit code: $EXIT_CODE)"
    fi
    exit $EXIT_CODE
fi

echo ""
echo "=== Results ==="
echo "Check the following files:"
echo ""
echo "📊 Summary:"
echo "  form.md          - Latest check summary"
echo ""
echo "🧠 Memory & Context:"
echo "  memory.pkl       - Persistent memory (binary)"
echo "  context.json     - Current context (JSON)"
echo "  CONTEXT.md       - Human-readable context"
echo "  history.json     - Check history"
echo ""
echo "📁 History保存:"
echo "  history/         - Images and analysis files"
echo ""
echo "📋 Logs:"
echo "  spectator.log    - Detailed execution logs"
echo "  cron.log         - Cron execution logs (this run)"

echo ""
echo "=== Session Complete ==="
if [ "$MODE" = "now" ]; then
    echo "Mode: ⚡ FORCE EXECUTION"
    echo "Next scheduled cron run: $(date -d '+1 hour' '+%H:00')"
else
    echo "Mode: ⏰ NORMAL EXECUTION"
    echo "Next check scheduled for: $(date -d '+1 hour' '+%H:%M')"
fi