#!/usr/bin/env python3
"""
Spectator v2 - Camera monitoring with history
OPTIMIZED FOR qwen3.5:4b with vision support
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

# Configuration - OPTIMIZED FOR qwen3.5:4b
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")  # 4b works with vision
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "45"))  # Longer for vision
OLLAMA_CONTEXT_SIZE = int(os.environ.get("OLLAMA_CONTEXT_SIZE", "40000"))  # Conservative

# Image processing configuration
IMAGE_MAX_WIDTH = int(os.environ.get("IMAGE_MAX_WIDTH", "640"))
IMAGE_MAX_HEIGHT = int(os.environ.get("IMAGE_MAX_HEIGHT", "480"))
IMAGE_QUALITY = int(os.environ.get("IMAGE_QUALITY", "85"))
IMAGE_MAX_SIZE_KB = int(os.environ.get("IMAGE_MAX_SIZE_KB", "100"))

# Logging configuration
LOG_MAX_SIZE_KB = int(os.environ.get("LOG_MAX_SIZE_KB", "100"))
LOG_NEURAL_REQUESTS = os.environ.get("LOG_NEURAL_REQUESTS", "true").lower() == "true"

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
IMAGES_SUBDIR = "images"
RESULTS_SUBDIR = "result"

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

def ensure_correct_model_loaded():
    """CRITICAL: Ensure ONLY the correct model is loaded, or skip execution"""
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

def process_image_simple(image_path, camera_name, timestamp):
    """Process image with qwen3.5:4b vision - OPTIMIZED VERSION"""
    logger.info("Processing image with qwen3.5:4b vision...")
    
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
        
        # SIMPLE English prompt - works best based on tests
        prompt = "What do you see in this security camera image?"
        
        # Simple request - NO options to avoid issues
        request = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "images": [image_base64],
            "stream": False
        }
        
        logger.info(f"Sending to {OLLAMA_MODEL}...")
        
        start_time = time.time()
        response = requests.post(
            f"{OLLAMA_HOST}/api/generate",
            json=request,
            timeout=OLLAMA_TIMEOUT
        )
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            data = response.json()
            response_text = data.get("response", "").strip()
            
            if response_text:
                logger.info(f"✅ Vision analysis successful ({response_time:.1f}s)")
                
                # Parse for people count
                people_count = "Unknown"
                if "person" in response_text.lower() or "people" in response_text.lower():
                    # Try to extract number
                    import re
                    numbers = re.findall(r'\d+', response_text)
                    if numbers:
                        people_count = numbers[0]
                
                # Build analysis
                analysis = f"""Number of People: {people_count}
People Visible: {response_text[:120]}...
Activities: See description above
Scene: Camera image analyzed with AI
Notes: Analyzed with {OLLAMA_MODEL} in {response_time:.1f}s"""
                
                return analysis
            else:
                logger.warning(f"Empty response from model ({response_time:.1f}s)")
                return create_basic_analysis(image_path)
        else:
            logger.warning(f"Vision failed: HTTP {response.status_code} ({response_time:.1f}s)")
            return create_basic_analysis(image_path)
            
    except Exception as e:
        logger.warning(f"Vision error: {e}")
        return create_basic_analysis(image_path)
    finally:
        # Clean up compressed image if created
        if 'compressed_image_path' in locals() and compressed_image_path and compressed_image_path.exists():
            try:
                os.unlink(compressed_image_path)
            except:
                pass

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

def log_neural_request(request_data, response_data, camera_name, timestamp):
    """Log neural network request and response"""
    if not LOG_NEURAL_REQUESTS:
        return
    
    log_dir = SCRIPT_DIR / "neural_logs"
    log_dir.mkdir(exist_ok=True)
    
    # Create log filename
    log_file = log_dir / f"neural_{camera_name}_{timestamp}.json"
    
    # Prepare log entry
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "camera": camera_name,
        "request": {
            "model": request_data.get("model"),
            "prompt": request_data.get("prompt"),
            "images_count": len(request_data.get("images", [])),
            "image_size_chars": len(request_data.get("images", [""])[0]) if request_data.get("images") else 0,
            "options": request_data.get("options")
        },
        "response": {
            "status": "success" if response_data else "failed",
            "response_text": response_data.get("response", "")[:500] if response_data else None,
            "response_length": len(response_data.get("response", "")) if response_data else 0,
            "full_response_keys": list(response_data.keys()) if response_data else []
        }
    }
    
    # Save log
    try:
        with open(log_file, 'w') as f:
            json.dump(log_entry, f, indent=2, ensure_ascii=False)
        logger.info(f"Neural request logged: {log_file}")
        
        # Clean old logs if too large
        cleanup_old_logs(log_dir)
        
    except Exception as e:
        logger.warning(f"Failed to log neural request: {e}")

def cleanup_old_logs(log_dir):
    """Clean up old logs to stay within size limit"""
    try:
        # Get all log files
        log_files = list(log_dir.glob("neural_*.json"))
        if not log_files:
            return
        
        # Sort by modification time (oldest first)
        log_files.sort(key=lambda x: x.stat().st_mtime)
        
        # Calculate total size
        total_size = sum(f.stat().st_size for f in log_files)
        max_size_bytes = LOG_MAX_SIZE_KB * 1024
        
        # Remove oldest files until under limit
        removed = 0
        while total_size > max_size_bytes and log_files:
            oldest = log_files.pop(0)
            total_size -= oldest.stat().st_size
            oldest.unlink()
            removed += 1
        
        if removed > 0:
            logger.info(f"Cleaned up {removed} old neural log files")
            
    except Exception as e:
        logger.warning(f"Failed to clean up old logs: {e}")

def create_basic_analysis(image_path):
    """Create basic analysis when vision fails"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_size = os.path.getsize(image_path) if os.path.exists(image_path) else 0
    
    analysis = f"""Number of People: 0
People Visible: No AI analysis available
Activities: Image saved only
Scene: Camera image captured at {timestamp}
Notes: Vision analysis failed or not available"""
    
    return analysis

def check_camera(url, camera_name):
    """Check a single camera"""
    import requests
    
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
        # Capture image with timeout
        logger.info(f"Capturing from {url}")
        response = requests.get(url, timeout=15)
        
        if response.status_code == 200:
            # Save to temp file
            with tempfile.NamedTemporaryFile(suffix='.jpeg', delete=False) as tmp:
                tmp.write(response.content)
                temp_image = Path(tmp.name)
            
            logger.info(f"Captured successfully ({len(response.content)} bytes)")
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
        # Process image
        analysis = process_image_simple(temp_image, camera_name, timestamp)
        
        if analysis:
            # Save to history
            save_to_history(camera_name, timestamp, temp_image, analysis)
            
            result.update({
                'success': True,
                'analysis': analysis
            })
            
            logger.info(f"Check completed successfully")
        else:
            result['error'] = "Analysis failed"
            logger.warning(f"Analysis failed for {camera_name}")
    
    # Clean up temp file
    if temp_image and temp_image.exists():
        try:
            os.unlink(temp_image)
        except:
            pass
    
    return result

def save_to_history(camera_name, timestamp, image_path, analysis):
    """Save image and analysis to history directory"""
    
    # Create camera-specific directories
    camera_dir = HISTORY_DIR / camera_name
    images_dir = camera_dir / IMAGES_SUBDIR
    results_dir = camera_dir / RESULTS_SUBDIR
    
    images_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    
    # Save image
    image_filename = f"{timestamp}.jpeg"
    image_dest = images_dir / image_filename
    
    try:
        shutil.copy2(image_path, image_dest)
        logger.info(f"Image saved: {image_dest}")
    except Exception as e:
        logger.error(f"Error saving image: {e}")
        return False
    
    # Save analysis
    result_filename = f"{timestamp}.md"
    result_dest = results_dir / result_filename
    
    try:
        with open(result_dest, 'w') as f:
            f.write(f"# Analysis - {timestamp}\n\n")
            f.write(f"**Camera:** {camera_name}\n")
            f.write(f"**Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write("## Analysis Results\n\n")
            f.write(analysis)
            f.write("\n\n---\n")
            f.write(f"*Image saved at: {image_dest}*")
        
        logger.info(f"Analysis saved: {result_dest}")
        return True
        
    except Exception as e:
        logger.error(f"Error saving analysis: {e}")
        return False

def main():
    """Main function"""
    logger.info("=== Starting spectator (OPTIMIZED for qwen3.5:4b) ===")
    
    # CRITICAL: Check if correct model is loaded
    if not ensure_correct_model_loaded():
        logger.error("=== EXECUTION CANCELLED ===")
        logger.error("Wrong model loaded. Agent will not run to prevent memory issues.")
        return []
    
    # Check each camera
    all_results = []
    
    for i, url in enumerate(CAMERA_URLS, 1):
        # Extract camera name from IP address (last octet)
        import re
        match = re.search(r'(\d+\.\d+\.\d+\.(\d+))', url)
        if match:
            last_octet = match.group(2)
            camera_name = f"cam_{last_octet}"
        else:
            # Fallback: use index
            camera_name = f"cam_{i}"
        
        result = check_camera(url, camera_name)
        all_results.append(result)
    
    # Summary
    successful = sum(1 for r in all_results if r.get('success', False))
    logger.info(f"=== Summary: {successful}/{len(all_results)} successful ===")
    
    return all_results

if __name__ == "__main__":
    main()