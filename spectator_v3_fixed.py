#!/usr/bin/env python3
"""
Spectator v3 - Camera monitoring with context, memory and image database
FIXED VERSION
"""

import os
import sys
import json
import base64
import logging
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
import pickle

# Add current directory to path
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

# Load environment
if (SCRIPT_DIR / ".env").exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(SCRIPT_DIR / ".env")
    except ImportError:
        # dotenv not available, use os.environ directly
        import os
        # Read .env file manually
        with open(SCRIPT_DIR / ".env", "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    # Remove inline comments
                    if "#" in line:
                        line = line.split("#")[0].strip()
                    if "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        os.environ[key] = value

# Configuration
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "45"))
OLLAMA_CONTEXT_SIZE = int(os.environ.get("OLLAMA_CONTEXT_SIZE", "40000"))

# Image processing configuration
IMAGE_MAX_WIDTH = int(os.environ.get("IMAGE_MAX_WIDTH", "640"))
IMAGE_MAX_HEIGHT = int(os.environ.get("IMAGE_MAX_HEIGHT", "480"))
IMAGE_QUALITY = int(os.environ.get("IMAGE_QUALITY", "85"))
IMAGE_MAX_SIZE_KB = int(os.environ.get("IMAGE_MAX_SIZE_KB", "100"))

# Parse CAMERA_URLS from comma-separated string (required in .env)
camera_urls_str = os.environ.get("CAMERA_URLS", "")
if not camera_urls_str.strip():
    raise RuntimeError("CAMERA_URLS is not set. Please configure it in .env")
CAMERA_URLS = [url.strip() for url in camera_urls_str.split(",") if url.strip()]

# Other config
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "3300"))  # 55 minutes
HISTORY_ENABLED = os.environ.get("HISTORY_ENABLED", "true").lower() == "true"
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOG_FILE = os.environ.get("LOG_FILE", "spectator.log")

# Directories
HISTORY_DIR = SCRIPT_DIR / "history"
DATA_DIR = SCRIPT_DIR / "data"  # Image database for recognition
IMAGES_SUBDIR = "images"
RESULTS_SUBDIR = "result"
CONTEXT_FILE = SCRIPT_DIR / "context.json"
MEMORY_FILE = SCRIPT_DIR / "memory.pkl"
CONTEXT_MD_FILE = SCRIPT_DIR / "CONTEXT.md"

# Setup logging
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format='[%(asctime)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class MemorySystem:
    """Persistent memory system for the agent"""
    
    def __init__(self):
        self.memory_file = MEMORY_FILE
        self.context_file = CONTEXT_FILE
        self.context_md_file = CONTEXT_MD_FILE
        self.data_dir = DATA_DIR
        
        # Ensure directories exist
        DATA_DIR.mkdir(exist_ok=True)
        
        # Load or initialize memory
        self.memory = self.load_memory()
        self.context = self.load_context()
        
    def load_memory(self):
        """Load binary memory from pickle file"""
        if self.memory_file.exists():
            try:
                with open(self.memory_file, 'rb') as f:
                    memory = pickle.load(f)
                return self.normalize_memory(memory)
            except Exception as e:
                logger.error(f"Failed to load memory: {e}")
                return self.initialize_memory()
        else:
            return self.initialize_memory()

    def normalize_memory(self, memory):
        """Normalize legacy memory structures to the current schema"""
        if not isinstance(memory, dict):
            return self.initialize_memory()

        memory.setdefault("version", "3.0")
        memory.setdefault("created", datetime.now().isoformat())
        memory.setdefault("updated", datetime.now().isoformat())

        legacy_sessions = memory.pop("session_history", None)
        sessions = memory.setdefault("sessions", [])
        if not sessions and isinstance(legacy_sessions, list):
            normalized_sessions = []
            for legacy_entry in legacy_sessions:
                if not isinstance(legacy_entry, dict):
                    continue

                timestamp = legacy_entry.get("timestamp", datetime.now().isoformat())
                check_results = legacy_entry.get("check_results", {})

                if isinstance(check_results, dict) and check_results:
                    for fallback_name, check_result in check_results.items():
                        check_result = check_result or {}
                        normalized_sessions.append({
                            "timestamp": timestamp,
                            "camera": check_result.get("camera_name", fallback_name),
                            "success": check_result.get("success", False),
                            "analysis": check_result.get("analysis"),
                            "error": check_result.get("error")
                        })
                else:
                    normalized_sessions.append({
                        "timestamp": timestamp,
                        "camera": legacy_entry.get("camera", "unknown"),
                        "success": legacy_entry.get("successful", legacy_entry.get("success", False)),
                        "analysis": legacy_entry.get("analysis"),
                        "error": legacy_entry.get("error")
                    })

            memory["sessions"] = normalized_sessions

        memory.setdefault("recognized_faces", [])
        memory.setdefault("camera_stats", {})
        memory.setdefault("ai_insights", [])

        performance = memory.setdefault("performance", {})
        performance.setdefault("total_checks", 0)
        performance.setdefault("successful_checks", 0)
        performance.setdefault("failed_checks", 0)
        performance.setdefault("avg_response_time", 0)

        return memory
    
    def initialize_memory(self):
        """Initialize empty memory structure"""
        memory = {
            "version": "3.0",
            "created": datetime.now().isoformat(),
            "updated": datetime.now().isoformat(),
            "sessions": [],
            "recognized_faces": [],
            "camera_stats": {},
            "ai_insights": [],
            "performance": {
                "total_checks": 0,
                "successful_checks": 0,
                "failed_checks": 0,
                "avg_response_time": 0
            }
        }
        self.save_memory(memory)
        return memory
    
    def save_memory(self, memory=None):
        """Save memory to pickle file"""
        if memory is None:
            memory = self.memory
        
        memory["updated"] = datetime.now().isoformat()
        
        try:
            with open(self.memory_file, 'wb') as f:
                pickle.dump(memory, f)
            logger.debug(f"Memory saved: {self.memory_file}")
            return True
        except Exception as e:
            logger.error(f"Failed to save memory: {e}")
            return False
    
    def load_context(self):
        """Load context from JSON file"""
        if self.context_file.exists():
            try:
                with open(self.context_file, 'r') as f:
                    context = json.load(f)
                return self.normalize_context(context)
            except Exception as e:
                logger.error(f"Failed to load context: {e}")
                return self.initialize_context()
        else:
            return self.initialize_context()

    def normalize_context(self, context):
        """Normalize legacy context structures to the current schema"""
        if not isinstance(context, dict):
            return self.initialize_context()

        context.setdefault("version", "3.0")
        context.setdefault("created", datetime.now().isoformat())
        context.setdefault("last_check", None)
        context.setdefault("known_objects", [])
        context.setdefault("camera_status", {})
        context.setdefault("system_state", "initialized")

        current_session = context.setdefault("current_session", {})
        current_session.setdefault("start_time", datetime.now().isoformat())
        current_session.setdefault("checks", [])
        current_session.setdefault("insights", [])

        return context
    
    def initialize_context(self):
        """Initialize empty context"""
        context = {
            "version": "3.0",
            "created": datetime.now().isoformat(),
            "last_check": None,
            "current_session": {
                "start_time": datetime.now().isoformat(),
                "checks": [],
                "insights": []
            },
            "known_objects": [],
            "camera_status": {},
            "system_state": "initialized"
        }
        self.save_context(context)
        self.update_context_md(context)
        return context
    
    def save_context(self, context=None):
        """Save context to JSON file"""
        if context is None:
            context = self.context
        
        try:
            with open(self.context_file, 'w') as f:
                json.dump(context, f, indent=2, ensure_ascii=False)
            logger.debug(f"Context saved: {self.context_file}")
            
            # Update human-readable context
            self.update_context_md(context)
            return True
        except Exception as e:
            logger.error(f"Failed to save context: {e}")
            return False
    
    def update_context_md(self, context=None):
        """Update human-readable CONTEXT.md file"""
        if context is None:
            context = self.context
        
        try:
            with open(self.context_md_file, 'w') as f:
                f.write("# SPECTATOR AGENT CONTEXT\n\n")
                f.write(f"**Version:** {context.get('version', 'unknown')}\n")
                f.write(f"**Last Updated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                
                f.write("## Current Session\n")
                session = context.get('current_session', {})
                f.write(f"- **Start Time:** {session.get('start_time', 'N/A')}\n")
                f.write(f"- **Checks Completed:** {len(session.get('checks', []))}\n")
                f.write(f"- **System State:** {context.get('system_state', 'unknown')}\n\n")
                
                f.write("## Camera Status\n")
                for camera, status in context.get('camera_status', {}).items():
                    f.write(f"- **{camera}:** {status.get('status', 'unknown')}\n")
                    if 'last_check' in status:
                        f.write(f"  - Last check: {status['last_check']}\n")
                f.write("\n")
                
                f.write("## Known Objects\n")
                for obj in context.get('known_objects', []):
                    f.write(f"- {obj.get('name', 'Unknown')}: {obj.get('description', 'No description')}\n")
                
                f.write("\n---\n")
                f.write("*This file is auto-generated. Do not edit manually.*\n")
            
            logger.debug(f"Context MD updated: {self.context_md_file}")
        except Exception as e:
            logger.error(f"Failed to update CONTEXT.md: {e}")
    
    def get_data_images(self):
        """Get all images from data directory for recognition"""
        images = []
        if self.data_dir.exists():
            for ext in ['.jpg', '.jpeg', '.png', '.gif']:
                for img_file in self.data_dir.glob(f"*{ext}"):
                    images.append({
                        "path": str(img_file),
                        "name": img_file.stem,
                        "size": img_file.stat().st_size,
                        "modified": datetime.fromtimestamp(img_file.stat().st_mtime).isoformat()
                    })
        return images
    
    def add_session_check(self, camera_name, result):
        """Add a check result to current session"""
        check_entry = {
            "timestamp": datetime.now().isoformat(),
            "camera": camera_name,
            "success": result.get('success', False),
            "analysis": result.get('analysis'),
            "error": result.get('error')
        }
        
        # Update memory
        self.memory = self.normalize_memory(self.memory)
        self.context = self.normalize_context(self.context)

        self.memory["sessions"].append(check_entry)
        self.memory["performance"]["total_checks"] += 1
        if result.get('success'):
            self.memory["performance"]["successful_checks"] += 1
        else:
            self.memory["performance"]["failed_checks"] += 1
        
        # Update context
        self.context["current_session"]["checks"].append(check_entry)
        self.context["last_check"] = datetime.now().isoformat()
        
        # Update camera status in context
        if camera_name not in self.context["camera_status"]:
            self.context["camera_status"][camera_name] = {}
        
        self.context["camera_status"][camera_name].update({
            "last_check": datetime.now().isoformat(),
            "status": "active" if result.get('success') else "error",
            "last_result": "success" if result.get('success') else f"error: {result.get('error', 'unknown')}"
        })
        
        # Save updates
        self.save_memory()
        self.save_context()
        
        return check_entry

def ensure_correct_model_loaded():
    """Ensure ONLY the correct model is loaded, or skip execution"""
    try:
        import requests
        
        # Check what model is loaded
        response = requests.get(f"{OLLAMA_HOST}/api/ps", timeout=5)
        if response.status_code != 200:
            logger.warning(f"Cannot check loaded models: HTTP {response.status_code}")
            return False
        
        data = response.json()
        loaded_models = data.get("models", [])
        
        if not loaded_models:
            logger.info("No models loaded - agent can proceed (will load correct model)")
            return True
        
        # Check which model is loaded
        loaded_names = [m.get("name", "unknown") for m in loaded_models]
        current_model = loaded_names[0]  # Assume first is the main one
        
        # Check if it's OUR model
        if OLLAMA_MODEL in current_model:
            logger.info(f"✅ Correct model '{OLLAMA_MODEL}' is already loaded")
            return True
        else:
            # WRONG model is loaded - CRITICAL ERROR
            logger.error(f"❌ CRITICAL: Wrong model loaded: '{current_model}'")
            logger.error(f"   Need model: '{OLLAMA_MODEL}'")
            logger.error("   Cannot proceed - would consume all memory!")
            logger.error("   Please unload current model or change OLLAMA_MODEL in .env")
            return False
            
    except Exception as e:
        logger.error(f"Error checking model: {e}")
        return False

def compress_image_for_ai(image_path):
    """Compress image for AI processing using configured limits"""
    try:
        from PIL import Image
        import io
        
        # Check current size
        current_size = os.path.getsize(image_path)
        current_size_kb = current_size / 1024
        
        # Open image
        img = Image.open(image_path)
        
        logger.info(f"Original image: {img.width}x{img.height}, {current_size_kb:.1f}KB")
        
        # Convert to RGB if needed
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGB')
        
        # Check if resizing needed
        needs_resize = img.width > IMAGE_MAX_WIDTH or img.height > IMAGE_MAX_HEIGHT
        
        if needs_resize:
            # Calculate new dimensions maintaining aspect ratio
            width_ratio = IMAGE_MAX_WIDTH / img.width
            height_ratio = IMAGE_MAX_HEIGHT / img.height
            ratio = min(width_ratio, height_ratio)
            
            new_width = int(img.width * ratio)
            new_height = int(img.height * ratio)
            
            logger.info(f"Resizing: {img.width}x{img.height} -> {new_width}x{new_height}")
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Save with compression
        output = io.BytesIO()
        img.save(output, format='JPEG', quality=IMAGE_QUALITY, optimize=True)
        compressed_data = output.getvalue()
        compressed_size_kb = len(compressed_data) / 1024
        
        # Check if still too large
        if compressed_size_kb > IMAGE_MAX_SIZE_KB:
            logger.info(f"Still too large ({compressed_size_kb:.1f}KB > {IMAGE_MAX_SIZE_KB}KB), reducing quality...")
            # Reduce quality further
            for quality in [75, 65, 55, 45]:
                output = io.BytesIO()
                img.save(output, format='JPEG', quality=quality, optimize=True)
                compressed_data = output.getvalue()
                compressed_size_kb = len(compressed_data) / 1024
                
                if compressed_size_kb <= IMAGE_MAX_SIZE_KB:
                    logger.info(f"Quality {quality} gives {compressed_size_kb:.1f}KB")
                    break
        
        # Save to temp file
        with tempfile.NamedTemporaryFile(suffix='.jpeg', delete=False) as tmp:
            tmp.write(compressed_data)
            compressed_path = Path(tmp.name)
        
        logger.info(f"Compressed: {compressed_size_kb:.1f}KB (reduced by {((current_size_kb - compressed_size_kb) / current_size_kb * 100):.1f}%)")
        
        return compressed_path
        
    except Exception as e:
        logger.warning(f"Image compression failed: {e}")
        return None

def get_recent_checks(memory):
    """Get recent checks for context"""
    recent = memory.get("sessions", [])[-3:]  # Last 3 checks
    if not recent:
        return "No check history available"
    
    result = []
    for check in recent:
        timestamp = check.get("timestamp")
        try:
            time_str = datetime.fromisoformat(timestamp).strftime("%H:%M") if timestamp else "??:??"
        except ValueError:
            time_str = "??:??"

        camera_name = check.get("camera") or check.get("camera_name") or "unknown"
        is_success = check.get("success")
        if is_success is None:
            is_success = check.get("successful", False)

        result.append(f"- {time_str}: {camera_name} - {'✅' if is_success else '❌'}")
    
    return "\n".join(result)

def get_known_objects(context):
    """Get known objects for context"""
    objects = context.get("known_objects", [])
    if not objects:
        return "No known objects in database"
    
    result = []
    for obj in objects:
        result.append(f"- {obj.get('name', 'Unknown')}: {obj.get('description', 'No description')}")
    
    return "\n".join(result)

def parse_ai_response(response_text):
    """Parse AI response into structured data"""
    parsed = {}
    lines = response_text.split('\n')
    
    current_section = None
    section_content = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        # Check for section headers
        if ':' in line and len(line.split(':')[0].strip()) < 30:
            key, value = line.split(':', 1)
            key = key.strip()
            value = value.strip()
            parsed[key] = value
        elif line.endswith(':'):
            # Start of a section
            if current_section and section_content:
                parsed[current_section] = '\n'.join(section_content)
            current_section = line[:-1]
            section_content = []
        elif current_section:
            section_content.append(line)
        else:
            # General text
            if 'Details' not in parsed:
                parsed['Details'] = line
            else:
                parsed['Details'] += '\n' + line
    
    # Add last section
    if current_section and section_content:
        parsed[current_section] = '\n'.join(section_content)
    
    return parsed

def process_image_with_context(image_path, camera_name, timestamp, memory_system):
    """Process image with full context and memory"""
    logger.info(f"Processing image with context and memory...")
    
    if not image_path.exists():
        logger.error(f"Image file not found: {image_path}")
        return None
    
    try:
        import requests
        
        # Compress image for AI processing
        compressed_image_path = compress_image_for_ai(image_path)
        
        # Read and encode image (use compressed if available)
        use_path = compressed_image_path if compressed_image_path else image_path
        with open(use_path, "rb") as f:
            image_data = f.read()
        image_base64 = base64.b64encode(image_data).decode('utf-8')

        logger.info(f"Image size: {len(image_data)} bytes")

        # Get context from memory system
        memory = memory_system.memory
        context = memory_system.context
        data_images = memory_system.get_data_images()

        recent_checks = get_recent_checks(memory)
        known_objects = get_known_objects(context)

        prompt = f"""Analyze the security camera image from \"{camera_name}\".

    System context:
    - Recent checks:
{recent_checks}
    - Known objects in database: {len(data_images)} images

    Please provide:
    People count: [number or 0]
    Scene description: [short description]
    Detected objects: [list]
    Activity: [what is happening]
    Changes: [difference from normal state]
    Details: [detailed analysis]"""

        request = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "images": [image_base64],
            "stream": False,
            "options": {
                "num_ctx": OLLAMA_CONTEXT_SIZE
            }
        }

        logger.info(f"Sending to {OLLAMA_MODEL} with context...")

        start_time = time.time()
        response = requests.post(
            f"{OLLAMA_HOST}/api/generate",
            json=request,
            timeout=OLLAMA_TIMEOUT
        )
        response_time = time.time() - start_time

        if response.status_code == 200:
            data = response.json()
            response_text = data.get("response", "")

            if response_text and response_text.strip():
                logger.info(f"✅ AI analysis successful ({response_time:.1f}s)")

                parsed = parse_ai_response(response_text)

                analysis = f"""## Camera Analysis: {camera_name}

**Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Model:** {OLLAMA_MODEL}
**Processing Time:** {response_time:.1f}s

### Results:
**People Count:** {parsed.get('People count', parsed.get('people_count', 'Unknown'))}
**Scene Description:** {parsed.get('Scene description', parsed.get('scene_description', 'Not specified'))}
**Detected Objects:** {parsed.get('Detected objects', parsed.get('detected_objects', 'None'))}
**Activity:** {parsed.get('Activity', parsed.get('activity', 'Unknown'))}
**Changes:** {parsed.get('Changes', parsed.get('changes', 'Not specified'))}

### Detailed Analysis:
{parsed.get('Details', parsed.get('details', response_text[:500]))}

### System Context:
- Total checks: {memory['performance']['total_checks']}
- Known objects: {len(context.get('known_objects', []))}
- Database images: {len(data_images)}

---
*Generated automatically*"""

                memory["ai_insights"].append({
                    "timestamp": datetime.now().isoformat(),
                    "camera": camera_name,
                    "insight": parsed.get('Details', parsed.get('details', ''))[:200],
                    "people_count": parsed.get('People count', parsed.get('people_count', 'Unknown')),
                    "response_time": response_time
                })

                return analysis
            else:
                logger.warning(f"Empty response from AI ({response_time:.1f}s)")
                return create_basic_analysis(image_path, camera_name)
        else:
            logger.warning(f"AI request failed: HTTP {response.status_code} ({response_time:.1f}s)")
            return create_basic_analysis(image_path, camera_name)

    except Exception as e:
        logger.warning(f"AI analysis error: {e}")
        return create_basic_analysis(image_path, camera_name)
    finally:
        if 'compressed_image_path' in locals() and compressed_image_path and compressed_image_path.exists():
            try:
                os.unlink(compressed_image_path)
            except:
                pass


def create_basic_analysis(image_path, camera_name):
    """Create fallback analysis when AI vision fails"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_size = os.path.getsize(image_path) if os.path.exists(image_path) else 0
    return f"""## Camera Analysis: {camera_name}

**Time:** {timestamp}
**Status:** AI analysis unavailable

### Basic Information:
- Image saved ({file_size} bytes)
- AI processing was not completed

*Automatic fallback analysis without neural processing*"""


def check_camera_with_context(url, camera_name, memory_system):
    """Capture and analyze one camera with full context"""
    import requests as req

    logger.info(f"=== Checking {camera_name} ({url}) ===")

    result = {
        'camera': camera_name,
        'success': False,
        'error': None,
        'analysis': None
    }

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    temp_image = None

    try:
        logger.info(f"Capturing from {url}")
        response = req.get(url, timeout=15)

        if response.status_code == 200:
            with tempfile.NamedTemporaryFile(suffix='.jpeg', delete=False) as tmp:
                tmp.write(response.content)
                temp_image = Path(tmp.name)
            logger.info(f"Captured: {len(response.content)} bytes")
            captured = True
        else:
            logger.error(f"HTTP {response.status_code}")
            result['error'] = f"HTTP {response.status_code}"
            captured = False

    except Exception as e:
        logger.error(f"Capture error: {e}")
        result['error'] = str(e)
        captured = False

    if captured and temp_image and temp_image.exists():
        analysis = process_image_with_context(temp_image, camera_name, timestamp, memory_system)

        if analysis:
            save_to_history(camera_name, timestamp, temp_image, analysis)
            result.update({'success': True, 'analysis': analysis})
            logger.info(f"Check completed successfully")
        else:
            result['error'] = "Analysis failed"
            logger.warning(f"Analysis failed for {camera_name}")

    if temp_image and temp_image.exists():
        try:
            os.unlink(temp_image)
        except:
            pass

    memory_system.add_session_check(camera_name, result)
    return result


def save_to_history(camera_name, timestamp, image_path, analysis):
    """Save captured image and analysis to history directory"""
    camera_dir = HISTORY_DIR / camera_name
    images_dir = camera_dir / IMAGES_SUBDIR
    results_dir = camera_dir / RESULTS_SUBDIR

    images_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    image_dest = images_dir / f"{timestamp}.jpeg"
    try:
        shutil.copy2(image_path, image_dest)
        logger.info(f"Image saved: {image_dest}")
    except Exception as e:
        logger.error(f"Error saving image: {e}")
        return False

    result_dest = results_dir / f"{timestamp}.md"
    try:
        with open(result_dest, 'w') as f:
            f.write(f"# Analysis - {timestamp}\n\n")
            f.write(f"**Camera:** {camera_name}\n")
            f.write(f"**Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write("## Analysis Results\n\n")
            f.write(analysis)
            f.write(f"\n\n---\n*Image saved at: {image_dest}*")
        logger.info(f"Analysis saved: {result_dest}")
        return True
    except Exception as e:
        logger.error(f"Error saving analysis: {e}")
        return False


def main():
    """Main entry point"""
    logger.info("=== Starting Spectator Agent v3 ===")

    # CRITICAL: Check correct model is loaded
    if not ensure_correct_model_loaded():
        logger.error("=== EXECUTION CANCELLED: wrong model loaded ===")
        return []

    # Initialize memory system
    memory_system = MemorySystem()
    logger.info("Memory system initialized")

    # Check each camera
    all_results = []
    import re

    for i, url in enumerate(CAMERA_URLS, 1):
        match = re.search(r'(\d+\.\d+\.\d+\.(\d+))', url)
        if match:
            camera_name = f"cam_{match.group(2)}"
        else:
            camera_name = f"cam_{i}"

        result = check_camera_with_context(url, camera_name, memory_system)
        all_results.append(result)

    successful = sum(1 for r in all_results if r.get('success', False))
    logger.info(f"=== Summary: {successful}/{len(all_results)} successful ===")

    # Persist memory
    memory_system.save_memory()

    return all_results


if __name__ == "__main__":
    main()
