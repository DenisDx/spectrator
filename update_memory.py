#!/usr/bin/env python3
"""
Memory updater for Spectator agent
Updates MEMORY.md with operational data
"""

import os
import json
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent

# Load .env if available
if (SCRIPT_DIR / ".env").exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(SCRIPT_DIR / ".env")
    except ImportError:
        with open(SCRIPT_DIR / ".env", "r") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    if "#" in _line:
                        _line = _line.split("#")[0].strip()
                    _k, _v = _line.split("=", 1)
                    os.environ[_k.strip()] = _v.strip().strip('"').strip("'")

_camera_urls_str = os.environ.get("CAMERA_URLS", "")
CAMERA_URLS = [u.strip() for u in _camera_urls_str.split(",") if u.strip()]
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "")
MEMORY_FILE = SCRIPT_DIR / "MEMORY.md"
CONTEXT_FILE = SCRIPT_DIR / "CONTEXT.md"
HISTORY_DIR = SCRIPT_DIR / "history"
LOG_FILE = SCRIPT_DIR / "spectator.log"
LAST_CHECK_FILE = SCRIPT_DIR / "last_check.txt"

def read_memory():
    """Read current memory file"""
    if MEMORY_FILE.exists():
        with open(MEMORY_FILE, 'r') as f:
            return f.read()
    return ""

def update_performance_metrics():
    """Update performance metrics in memory"""
    # Count total checks from log file
    total_checks = 0
    successful_checks = 0
    
    if LOG_FILE.exists():
        with open(LOG_FILE, 'r') as f:
            for line in f:
                if "=== Starting spectator" in line:
                    total_checks += 1
                if "=== Spectator check completed ===" in line:
                    successful_checks += 1
    
    # Count history entries
    history_entries = 0
    if HISTORY_DIR.exists():
        for camera_dir in HISTORY_DIR.iterdir():
            if camera_dir.is_dir():
                result_dir = camera_dir / "result"
                if result_dir.exists():
                    history_entries += len(list(result_dir.glob("*.md")))
    
    # Get last check time
    last_check = "Never"
    if LAST_CHECK_FILE.exists():
        try:
            with open(LAST_CHECK_FILE, 'r') as f:
                timestamp = float(f.read().strip())
                last_check = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
        except:
            pass
    
    return {
        "total_checks": total_checks,
        "successful_checks": successful_checks,
        "history_entries": history_entries,
        "last_check": last_check
    }

def update_context():
    """Update context file with current state"""
    metrics = update_performance_metrics()
    
    cameras_list = "\n".join(f"  - Camera {i+1}: {url}" for i, url in enumerate(CAMERA_URLS)) or "  - (not configured)"
    ai_model_str = OLLAMA_MODEL or "(not configured)"

    context = f"""# CONTEXT.md - Spectator Agent Context

## Current Session Context
**Last Check:** {metrics['last_check']}
**Next Check:** {(datetime.now().timestamp() + 3600):.0f}
**Status:** Active

## Active Tasks
1. Hourly camera monitoring
2. Image analysis with AI
3. History maintenance
4. Form updates

## Recent Observations
- Total checks performed: {metrics['total_checks']}
- Successful checks: {metrics['successful_checks']}
- History entries saved: {metrics['history_entries']}

## System State
- **Ollama Status:** [Check on next run]
- **Camera Status:** [Check on next run]
- **Storage Usage:** Calculating...
- **Last Error:** None

## Configuration State
- Cameras configured: {len(CAMERA_URLS)}
- AI Model: {ai_model_str}
- Last successful check: {metrics['last_check']}
- Total checks: {metrics['total_checks']}

## Session Notes
- Memory last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
- Agent directory: {SCRIPT_DIR}
"""
    
    with open(CONTEXT_FILE, 'w') as f:
        f.write(context)
    
    print(f"Context updated: {CONTEXT_FILE}")

def update_memory():
    """Update main memory file"""
    metrics = update_performance_metrics()
    
    cameras_list = "\n".join(f"  - Camera {i+1}: (see .env CAMERA_URLS)" for i in range(len(CAMERA_URLS))) or "  - (not configured)"
    ai_model_str = OLLAMA_MODEL or "(not configured)"

    memory_template = """# MEMORY.md - Spectator Agent Memory

## Identity
- **Name:** Spectator
- **Purpose:** Monitor cameras, analyze images, maintain history

## Configuration
- **Cameras:** {cameras_count} cameras configured (see .env CAMERA_URLS)
- **Schedule:** Hourly checks
- **AI Model:** {ai_model} via Ollama
- **History:** Enabled

## Operational Notes
- Checks cameras every hour at :00
- Saves images and analysis to history directory
- Maintains logs for debugging

## Performance Metrics
- Total checks performed: {{total_checks}}
- Successful checks: {{successful_checks}}
- History entries: {{history_entries}}
- Last check: {{last_check}}

## Issues & Resolutions
- [Add issues and resolutions as they occur]

## Camera Status History
- [Track camera availability and performance over time]

## AI Analysis Patterns
- [Note common patterns in image analysis]
""".format(
        cameras_count=len(CAMERA_URLS),
        ai_model=ai_model_str
    )
    
    memory_content = memory_template.format(
        total_checks=metrics['total_checks'],
        successful_checks=metrics['successful_checks'],
        history_entries=metrics['history_entries'],
        last_check=metrics['last_check']
    )
    
    with open(MEMORY_FILE, 'w') as f:
        f.write(memory_content)
    
    print(f"Memory updated: {MEMORY_FILE}")

def main():
    """Main function"""
    print("=== Updating Spectator Agent Memory ===")
    
    # Create memory file if it doesn't exist
    if not MEMORY_FILE.exists():
        print("Creating initial memory file...")
    
    # Update both files
    update_memory()
    update_context()
    
    print("=== Update Complete ===")

if __name__ == "__main__":
    main()