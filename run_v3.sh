#!/bin/bash
# Run Spectator Agent v3 with context and memory
# Usage: ./run_v3.sh [now|status|help]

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
            echo "Spectator Agent v3 - Camera monitoring with context and memory"
            echo ""
            echo "Modes:"
            echo "  now     - Force immediate execution (ignore interval check)"
            echo "  status  - Show agent status without executing"
            echo "  help    - Show this help message"
            echo ""
            echo "Features:"
            echo "  - AI image analysis with qwen3.5"
            echo "  - Persistent memory between sessions"
            echo "  - Context-aware prompts"
            echo "  - Image database for recognition (data/ directory)"
            echo "  - Memory safety checks"
            echo ""
            echo "See README.md for full documentation"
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
    echo "=== SPECTATOR AGENT v3 STATUS ==="
    echo "Agent Directory: $AGENT_DIR"
    echo "Time: $(date)"
    echo "Version: 3.0 (with context and memory)"
    echo ""
    
    # Check memory files
    echo "🧠 Memory & Context Files:"
    if [ -f "memory.pkl" ]; then
        SIZE=$(stat -c%s memory.pkl 2>/dev/null || echo "?")
        echo "  - memory.pkl: ✓ Exists ($SIZE bytes) - binary memory"
    else
        echo "  - memory.pkl: ✗ Missing (will be created)"
    fi
    
    if [ -f "context.json" ]; then
        SIZE=$(stat -c%s context.json 2>/dev/null || echo "?")
        echo "  - context.json: ✓ Exists ($SIZE bytes) - JSON context"
    else
        echo "  - context.json: ✗ Missing (will be created)"
    fi
    
    if [ -f "CONTEXT.md" ]; then
        SIZE=$(stat -c%s CONTEXT.md 2>/dev/null || echo "?")
        echo "  - CONTEXT.md: ✓ Exists ($SIZE bytes) - human-readable"
        echo ""
        echo "=== CONTEXT PREVIEW ==="
        head -20 CONTEXT.md
        echo "..."
    else
        echo "  - CONTEXT.md: ✗ Missing (will be created)"
    fi
    
    # Check data directory
    echo ""
    echo "📁 Data Directory (for recognition):"
    if [ -d "data" ]; then
        IMG_COUNT=$(find data -name "*.jpg" -o -name "*.jpeg" -o -name "*.png" 2>/dev/null | wc -l)
        echo "  - data/: ✓ Exists ($IMG_COUNT images for recognition)"
        if [ $IMG_COUNT -gt 0 ]; then
            echo "    Images:"
            find data -name "*.jpg" -o -name "*.jpeg" -o -name "*.png" 2>/dev/null | head -5 | sed 's/^/      - /'
            if [ $IMG_COUNT -gt 5 ]; then
                echo "      ... and $((IMG_COUNT - 5)) more"
            fi
        fi
    else
        echo "  - data/: ✗ Missing (create for image recognition database)"
        echo "    mkdir -p data"
        echo "    # Add .jpg/.png images for AI to recognize"
    fi
    
    # Check history
    echo ""
    echo "📊 History Directory:"
    if [ -d "history" ]; then
        for cam_dir in history/*/; do
            if [ -d "$cam_dir" ]; then
                CAM_NAME=$(basename "$cam_dir")
                IMG_COUNT=$(find "$cam_dir/images" -name "*.jpeg" 2>/dev/null | wc -l)
                RESULT_COUNT=$(find "$cam_dir/result" -name "*.md" 2>/dev/null | wc -l)
                echo "  - $CAM_NAME/: ✓ $IMG_COUNT images, $RESULT_COUNT analyses"
            fi
        done
    else
        echo "  - history/: ✗ Missing (will be created)"
    fi
    
    # Check logs
    echo ""
    echo "📋 Log Files:"
    if [ -f "spectator.log" ]; then
        echo "  - spectator.log: ✓ Exists (last 5 lines)"
        tail -5 spectator.log 2>/dev/null | sed 's/^/    /' || echo "    (empty or unreadable)"
    else
        echo "  - spectator.log: ✗ Missing"
    fi
    
    if [ -f "cron.log" ]; then
        echo "  - cron.log: ✓ Exists"
    else
        echo "  - cron.log: ✗ Missing"
    fi
    
    # Check neural logs
    if [ -d "neural_logs" ]; then
        LOG_COUNT=$(find neural_logs -name "*.json" 2>/dev/null | wc -l)
        echo "  - neural_logs/: ✓ $LOG_COUNT neural request logs"
    fi
    
    echo ""
    echo "=== CONFIGURATION ==="
    echo "OLLAMA_MODEL: ${OLLAMA_MODEL:-not set}"
    echo "CAMERA_URLS: ${CAMERA_URLS:-not set}"
    echo "CHECK_INTERVAL: ${CHECK_INTERVAL:-3300} seconds"
    
    exit 0
fi

# Normal or force mode
if [ "$FORCE_NOW" = true ]; then
    echo "=== FORCE MODE: Spectator Agent v3 ==="
    echo "Mode: ⚡ FORCE NOW (ignoring interval check)"
    # Delete last check file to force execution
    rm -f last_check.txt
else
    echo "=== NORMAL MODE: Spectator Agent v3 ==="
    echo "Mode: 🕐 NORMAL (checking interval)"
    
    # Check last execution time
    if [ -f "last_check.txt" ]; then
        LAST_CHECK=$(cat last_check.txt)
        CURRENT_TIME=$(date +%s)
        ELAPSED=$((CURRENT_TIME - LAST_CHECK))
        
        echo "Last check: $(date -d @$LAST_CHECK)"
        echo "Elapsed: $ELAPSED seconds"
        
        if [ $ELAPSED -lt ${CHECK_INTERVAL:-3300} ]; then
            echo "⏸️  Skipping - only $ELAPSED seconds since last check (need ${CHECK_INTERVAL:-3300})"
            exit 0
        fi
    else
        echo "No previous check recorded"
    fi
fi

echo "Agent Directory: $AGENT_DIR"
echo "Time: $(date)"
echo "Version: 3.0"

echo ""
echo "Initializing memory system..."

# Check if memory system is available
if python3 -c "import pickle, json" 2>/dev/null; then
    echo "✓ Memory system available"
else
    echo "⚠️  Memory system dependencies missing"
    echo "   Install: pip3 install pickle-mixin"
fi

echo ""
echo "Memory Files Status:"
if [ -f "memory.pkl" ]; then
    SIZE=$(stat -c%s memory.pkl 2>/dev/null || echo "?")
    echo "  - memory.pkl: ✓ Exists ($SIZE bytes)"
else
    echo "  - memory.pkl: ✗ Missing (will be created)"
fi

if [ -f "context.json" ]; then
    SIZE=$(stat -c%s context.json 2>/dev/null || echo "?")
    echo "  - context.json: ✓ Exists ($SIZE bytes)"
else
    echo "  - context.json: ✗ Missing (will be created)"
fi

if [ -f "CONTEXT.md" ]; then
    SIZE=$(stat -c%s CONTEXT.md 2>/dev/null || echo "?")
    echo "  - CONTEXT.md: ✓ Exists ($SIZE bytes)"
else
    echo "  - CONTEXT.md: ✗ Missing (will be created)"
fi

echo ""
echo "Data Directory:"
if [ -d "data" ]; then
    IMG_COUNT=$(find data -name "*.jpg" -o -name "*.jpeg" -o -name "*.png" 2>/dev/null | wc -l)
    echo "  - data/: ✓ Exists ($IMG_COUNT images for recognition)"
else
    echo "  - data/: ✗ Missing (no images for recognition)"
fi

echo ""
echo "=== Executing Main Agent v3 ==="

# Run the agent v3
python3 spectator_v3_fixed.py

AGENT_EXIT=$?

echo ""
echo "=== Agent Execution Complete ==="

if [ $AGENT_EXIT -eq 0 ]; then
    echo "Status: ✅ SUCCESS"
    
    # Update last check time
    date +%s > last_check.txt
    
    # Create/update form.md with latest results
    cat > form.md << EOF
# Spectator Agent v3 Check

**Time:** $(date)
**Status:** ✅ Success
**Mode:** ${MODE}
**Version:** 3.0

## Results
Check the following files:

🧠 Memory & Context:
  memory.pkl       - Persistent memory (binary)
  context.json     - Current context (JSON)
  CONTEXT.md       - Human-readable context

📁 Data Directory:
  data/            - Images for recognition ($IMG_COUNT images)

📊 History保存:
  history/         - Images and analysis files

📋 Logs:
  spectator.log    - Detailed execution logs
  cron.log         - Cron execution logs (this run)

## Next Steps
1. Check CONTEXT.md for current system state
2. Add images to data/ for better recognition
3. Review history/ for captured images and analyses

---
*Generated automatically by Spectator Agent v3*
EOF
    
else
    echo "Status: ❌ FAILED (exit code: $AGENT_EXIT)"
    
    cat > form.md << EOF
# Spectator Agent v3 Check

**Time:** $(date)
**Status:** ❌ Failed (exit code: $AGENT_EXIT)
**Mode:** ${MODE}
**Version:** 3.0

## Error
Agent execution failed. Check logs for details.

📋 Logs:
  spectator.log    - Detailed execution logs
  cron.log         - Cron execution logs

## Troubleshooting
1. Check .env configuration
2. Verify Ollama is running and model is loaded
3. Check camera URLs are accessible
4. Review spectator.log for errors

---
*Generated automatically by Spectator Agent v3*
EOF
fi

echo ""
echo "=== Results ==="
echo "Check the following files:"
echo ""
echo "🧠 Memory & Context:"
echo "  memory.pkl       - Persistent memory (binary)"
echo "  context.json     - Current context (JSON)"
echo "  CONTEXT.md       - Human-readable context"
echo ""
echo "📁 Data Directory:"
echo "  data/            - Images for recognition"
echo ""
echo "📊 History保存:"
echo "  history/         - Images and analysis files"
echo ""
echo "📋 Logs:"
echo "  spectator.log    - Detailed execution logs"
echo "  cron.log         - Cron execution logs (this run)"

echo ""
echo "=== Session Complete ==="
if [ "$FORCE_NOW" = true ]; then
    echo "Mode: ⚡ FORCE EXECUTION"
    NEXT_HOUR=$(( ($(date +%H) + 1) % 24 ))
    echo "Next scheduled cron run: ${NEXT_HOUR}:00"
else
    echo "Mode: 🕐 NORMAL EXECUTION"
    NEXT_CHECK=$(( $(date +%s) + ${CHECK_INTERVAL:-3300} ))
    echo "Next check: $(date -d @$NEXT_CHECK)"
fi

exit $AGENT_EXIT