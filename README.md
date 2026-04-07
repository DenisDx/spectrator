# Spectator Agent v3

Autonomous agent for IP camera monitoring with AI image analysis, context, and memory.

## Main Features

- IP camera monitoring with periodic captures from multiple cameras
- AI image analysis using qwen3.5
- Session context and persistent memory between runs
- Image knowledge base from the data/ directory
- Automatic image compression for AI requests
- Memory-safe model checks before execution

## File Structure

```text
agents/spectator/
├── .env                    # Configuration (required)
├── .env.example            # Example configuration
├── spectator_v3_fixed.py   # Main v3 script
├── run_isolated.sh         # Isolated launcher script
├── run_v3.sh               # v3 launcher script
├── README.md               # Documentation
│
├── data/                   # Image knowledge base (recognition context)
│   ├── person1.jpg
│   ├── car_blue.jpg
│   └── ...
│
├── history/                # Check history
│   ├── cam_195/
│   │   ├── images/
│   │   └── result/
│   └── cam_85/
│
├── neural_logs/            # Neural request logs (optional)
│
└── Cross-session memory:
    ├── memory.pkl          # Binary memory (pickle)
    ├── context.json        # Current context (JSON)
    └── CONTEXT.md          # Human-readable context
```

## Configuration (.env)

Create .env from .env.example:

```env
# Ollama HTTP API configuration
OLLAMA_HOST="http://localhost:11434"
OLLAMA_MODEL="qwen3.5:4b"        # Analysis model
OLLAMA_TIMEOUT="45"              # AI request timeout
OLLAMA_CONTEXT_SIZE="40000"      # Prompt context limit

# Camera configuration
CAMERA_URLS="http://192.168.1.1/photo,http://192.168.1.2/photo"

# Image processing configuration
IMAGE_MAX_WIDTH="640"            # Max width for AI
IMAGE_MAX_HEIGHT="480"           # Max height for AI
IMAGE_QUALITY="85"               # JPEG quality (1-100)
IMAGE_MAX_SIZE_KB="100"          # Max file size for AI

# Agent configuration
CHECK_INTERVAL="3300"            # Check interval (55 minutes)
HISTORY_ENABLED="true"           # Save history

# Cron-style shell environment
HOME="/home/your-user"
LOGNAME="your-user"
USER="your-user"

# Logging
LOG_LEVEL="INFO"                 # Logging level
LOG_FILE="spectator.log"         # Log file
```

`cron_style_run.sh` reads these variables from `.env` to reproduce the cron environment without hardcoded user-specific values.

## Run

Manual run:

```bash
cd /**path**/spectator
./run_isolated.sh now
./run_isolated.sh status
./run_isolated.sh help
```

Automatic run (cron):

```bash
0 * * * * cd /**path**/spectator && ./run_isolated.sh >> cron.log 2>&1
```

## How It Works

1. Memory initialization
- Loads memory.pkl, context.json, and data images.

2. Model validation
- Verifies that the expected model is loaded in Ollama.

3. Camera capture
- Captures one image per camera URL.
- Compresses images to configured limits.
- Saves originals to history/{camera}/images/.

4. Context-aware AI analysis
- Includes recent checks, known objects, and system stats.

5. Result persistence
- Stores analysis in history/{camera}/result/{timestamp}.md.
- Updates memory.pkl, context.json, and CONTEXT.md.

## Memory and Context Files

memory.pkl
- Full check history
- Recognized entities
- Performance statistics
- AI insights

context.json
- Current session data
- Camera status
- Known objects
- System state

CONTEXT.md
- Human-readable auto-generated status

## Image Knowledge Base (data/)

Place reference images in data/:
- people
- vehicles
- objects
- animals

Supported formats: .jpg, .jpeg, .png

## Monitoring

Logs:
- spectator.log: detailed runtime logs
- cron.log: cron execution logs
- neural_logs/: neural request logs

Status:

```bash
./run_isolated.sh status
```

Context preview:

```bash
cat CONTEXT.md
```

## Troubleshooting

Issue: Empty response from model
Solution:

```bash
ollama ps
ollama pull qwen3.5:4b
```

Issue: Wrong model loaded
Solution:
- unload the current model, or
- update OLLAMA_MODEL in .env

Issue: Camera URL is unreachable
Solution:
- validate URL and network connectivity

## Support

- Documentation: README.md
- Configuration template: .env.example
- Logs: spectator.log
- Runtime status: ./run_isolated.sh status

---

Last update: 2026-04-08
Version: 3.0
